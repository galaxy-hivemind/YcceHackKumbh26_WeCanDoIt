"""Regression tests for the SEC-001..SEC-007 review findings (ITERATION_001)."""

import io
import json
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient

from subsurface import errors as E
from subsurface.api import app as api_app
from subsurface.localization.tdoa import TdoaConfig, solve_tdoa
from subsurface.localization.types import load_recording_npz


def _npz(data, pos, meta=None, compressed=False):
    buf = io.BytesIO()
    kw = {"data": data, "fs": np.float64(1000), "sensor_positions": pos}
    if meta is not None:
        kw["meta_json"] = np.array(meta)
    (np.savez_compressed if compressed else np.savez)(buf, **kw)
    return buf.getvalue()


def _pos(n=4, scale=1.0):
    return np.array([[i * scale, (i % 2) * scale, (i % 3) * scale] for i in range(n)], dtype=float)


def _code(fn):
    with pytest.raises(E.InputValidationError) as e:
        fn()
    return e.value.code


@pytest.fixture
def client():
    return TestClient(api_app.app, headers={"host": "127.0.0.1:8765"})


def test_oversized_shape_rejected_before_allocation():
    # 100 channels x 1000 samples int8 compresses tiny; header check must stop it before astype.
    blob = _npz(np.zeros((100, 1000), dtype=np.int8), _pos(100), compressed=True)
    assert _code(lambda: load_recording_npz(blob)) == E.SHAPE_MISMATCH


def test_far_apart_sensors_rejected():
    blob = _npz(np.random.default_rng(0).standard_normal((4, 1000)), _pos(4, scale=5000.0))
    assert _code(lambda: load_recording_npz(blob)) == E.BAD_SENSOR_POSITION


def test_grid_budget_blocks_huge_search_space():
    rng = np.random.default_rng(3)
    pos = rng.uniform(-95, 95, (16, 3))  # wide array, 120 pairs: voxels x pairs exceeds the budget
    pairs = [(i, j) for i in range(16) for j in range(i + 1, 16)]
    with pytest.raises(E.InputValidationError) as e:
        solve_tdoa(pos, pairs, np.zeros(len(pairs)), np.ones(len(pairs)) * 1e-4, TdoaConfig())
    assert e.value.code == E.GRID_TOO_LARGE


@pytest.mark.parametrize("sensors", [5, {"a": 1}, "abc", None])
def test_malformed_sensor_metadata_is_typed_error(sensors):
    meta = json.dumps({"sensors": sensors})
    blob = _npz(np.random.default_rng(1).standard_normal((4, 1000)), _pos(4), meta=meta)
    assert _code(lambda: load_recording_npz(blob)) == E.BAD_FILE_FORMAT


def test_huge_amplitude_rejected():
    d = np.random.default_rng(2).standard_normal((4, 1000))
    d[0, 0] = 1e300
    assert _code(lambda: load_recording_npz(_npz(d, _pos(4)))) == E.NUMERIC_RANGE


def test_wrong_host_header_is_refused(client):
    r = client.get("/api/health", headers={"host": "evil.example:8765"})
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN_HOST"
    r = client.post("/api/synth", json={}, headers={"host": "evil.example:8765", "origin": "http://evil.example:8765"})
    assert r.status_code == 403


def test_oversized_content_length_refused_early(client):
    r = client.post("/api/recordings", content=b"x", headers={"content-length": str(10 * 1024**3)})
    assert r.status_code == 413 and r.json()["code"] == E.FILE_TOO_LARGE


def test_security_headers_on_error_responses(client):
    for r in (client.get("/api/nope"), client.get("/api/health", headers={"host": "evil.example"})):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "base-uri 'none'" in r.headers["content-security-policy"]


def test_store_is_bounded_by_bytes(monkeypatch):
    monkeypatch.setattr(api_app, "MAX_STORE_BYTES", 3 * 4 * 1000 * 8)
    store = api_app.OrderedDict()
    monkeypatch.setattr(api_app, "_recordings", store)
    from subsurface.localization.types import Recording, Sensor

    for i in range(10):
        rec = Recording(1000.0, [Sensor(f"S{j}", (j, 0, 0)) for j in range(4)], np.zeros((4, 1000)))
        api_app._put(store, str(i), (rec, None), 32)
    assert len(store) <= 3


def test_oversized_uncompressed_member_rejected():
    # A valid zip whose members are real; extra stored member pushes total over the uncompressed cap.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.npy", b"\0" * (70 * 1024 * 1024))
    assert _code(lambda: load_recording_npz(buf.getvalue())) == E.FILE_TOO_LARGE


def test_hijacking_member_named_data_is_refused():
    buf = io.BytesIO()
    small = io.BytesIO()
    np.save(small, np.zeros((4, 100)))
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.npy", small.getvalue())
        z.writestr("data", b"\0" * 1000)
        z.writestr("fs.npy", b"")
    assert _code(lambda: load_recording_npz(buf.getvalue())) == E.BAD_FILE_FORMAT


def test_huge_sensor_positions_header_rejected_before_allocation():
    blob = _npz(np.zeros((4, 100)), np.zeros((10_000_000, 3), dtype=np.int8), compressed=True)
    assert _code(lambda: load_recording_npz(blob)) == E.SHAPE_MISMATCH


def test_total_element_budget():
    blob = _npz(np.zeros((32, 200_000), dtype=np.float32), _pos(32), compressed=True)
    assert _code(lambda: load_recording_npz(blob)) == E.SHAPE_MISMATCH


def test_grid_budget_runs_before_pairwise_correlation(monkeypatch):
    from subsurface.localization import pipeline
    from subsurface.localization.types import Recording, Sensor

    def boom(*a, **k):
        raise AssertionError("GCC-PHAT must not run for a rejected geometry")

    monkeypatch.setattr(pipeline, "gcc_phat", boom)
    rng = np.random.default_rng(4)
    pos = rng.uniform(-95, 95, (16, 3))
    rec = Recording(2000.0, [Sensor(f"S{i}", tuple(p)) for i, p in enumerate(pos)], rng.standard_normal((16, 4000)))
    r = pipeline.localize(rec, pipeline.LocalizeConfig())
    assert r.status == "INVALID_INPUT" and r.estimate_m is None and r.reasons[0].startswith(E.GRID_TOO_LARGE)


def test_busy_returns_503(client, monkeypatch):
    for _ in range(2):
        assert api_app._localize_slots.acquire(blocking=False)
    try:
        s = client.post("/api/synth", json={}).json()
        r = client.post("/api/localize", json={"recording_id": s["recording_id"]})
        assert r.status_code == 503 and r.json()["detail"]["code"] == "BUSY"
    finally:
        api_app._localize_slots.release()
        api_app._localize_slots.release()
    assert api_app._localize_slots.acquire(blocking=False)  # slots were not leaked
    api_app._localize_slots.release()


@pytest.mark.parametrize("host", ["LOCALHOST:8765", "localhost.:8765", "127.0.0.1", "127.0.0.1:9999", "testserver"])
def test_host_variants_refused(client, host):
    assert client.get("/api/health", headers={"host": host}).status_code == 403


def test_origin_null_refused(client):
    assert client.post("/api/synth", json={}, headers={"origin": "null"}).status_code == 403


def _forged(shape, payload_elems=10, dtype=np.float64):
    """A valid .npy whose HEADER claims `shape` but whose payload holds only `payload_elems` values."""
    buf = io.BytesIO()
    np.lib.format.write_array_header_1_0(
        buf, {"descr": np.lib.format.dtype_to_descr(np.dtype(dtype)), "fortran_order": False, "shape": shape}
    )
    buf.write(np.zeros(payload_elems, dtype=dtype).tobytes())
    return buf.getvalue()


def _zip(members):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in members.items():
            z.writestr(k, v)
    return out.getvalue()


def _valid_members():
    b = io.BytesIO()
    np.save(b, np.random.default_rng(0).standard_normal((4, 500)))
    p = io.BytesIO()
    np.save(p, _pos(4))
    f = io.BytesIO()
    np.save(f, np.float64(1000))
    return {"data.npy": b.getvalue(), "sensor_positions.npy": p.getvalue(), "fs.npy": f.getvalue()}


def test_valid_member_set_loads():
    assert load_recording_npz(_zip(_valid_members())).n_channels == 4


def test_rejection_happens_before_any_array_is_loaded(monkeypatch):
    """Header checks must fire BEFORE np.load materialises arrays: loading any array here fails the test."""

    def no_load(self, key):
        raise AssertionError("array was materialised before the header check")

    monkeypatch.setattr(np.lib.npyio.NpzFile, "__getitem__", no_load)
    for blob in (
        _npz(np.zeros((100, 1000), dtype=np.int8), _pos(100), compressed=True),
        _npz(np.zeros((4, 100)), np.zeros((10_000_000, 3), dtype=np.int8), compressed=True),
        _npz(np.zeros((32, 200_000), dtype=np.float32), _pos(32), compressed=True),
    ):
        assert _code(lambda b=blob: load_recording_npz(b)) == E.SHAPE_MISMATCH


@pytest.mark.parametrize("claimed", [(32, 200_000), (4, 10**9), (10**6, 3)])
def test_forged_header_claiming_more_than_payload_is_refused(claimed):
    m = _valid_members()
    m["data.npy" if claimed[1] != 3 else "sensor_positions.npy"] = _forged(claimed)
    assert _code(lambda: load_recording_npz(_zip(m))) in (E.BAD_FILE_FORMAT, E.SHAPE_MISMATCH)


def test_negative_dimension_refused():
    m = _valid_members()
    m["data.npy"] = _forged((-4, -500))
    assert _code(lambda: load_recording_npz(_zip(m))) == E.BAD_FILE_FORMAT


@pytest.mark.parametrize("name", ["../data.npy", "data.npy/", "Data.npy", "DATA.NPY", "extra.npy"])
def test_unexpected_member_names_refused(name):
    m = _valid_members()
    m[name] = m["fs.npy"]
    assert _code(lambda: load_recording_npz(_zip(m))) == E.BAD_FILE_FORMAT


def test_non_scalar_fs_header_refused():
    m = _valid_members()
    b = io.BytesIO()
    np.save(b, np.ones(1000))
    m["fs.npy"] = b.getvalue()
    assert _code(lambda: load_recording_npz(_zip(m))) == E.BAD_FILE_FORMAT
