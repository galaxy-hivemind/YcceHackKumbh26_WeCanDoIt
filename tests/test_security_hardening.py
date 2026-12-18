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


def test_zip_header_forgery_still_cannot_expand():
    # A valid zip whose members are real; extra stored member pushes total over the uncompressed cap.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.npy", b"\0" * (70 * 1024 * 1024))
    assert _code(lambda: load_recording_npz(buf.getvalue())) == E.FILE_TOO_LARGE
