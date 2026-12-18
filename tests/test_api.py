"""API integration: data contracts, typed errors, and the security behaviours required by the iteration."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from subsurface.api import app as appmod
from subsurface.localization.synth import SynthConfig, generate
from subsurface.localization.types import recording_to_npz_bytes

client = TestClient(appmod.app, headers={"host": "127.0.0.1:8765"})


def test_synth_then_localize_roundtrip():
    s = client.post("/api/synth", json={"x_m": 3, "y_m": -2, "depth_m": 5, "snr_db": 10, "seed": 3}).json()
    assert s["ground_truth"]["source_m"] == [3.0, -2.0, -5.0] and len(s["sensors"]) == 8
    r = client.post("/api/localize", json={"recording_id": s["recording_id"]}).json()
    assert r["status"] == "DETECTED"
    assert r["error_m"] < 0.5
    assert r["notice"] and len(r["input_hash"]) == 64
    assert client.get(f"/api/results/{r['result_id']}").json()["estimate_m"] == r["estimate_m"]


def test_upload_valid_npz_and_localize():
    rec, truth = generate(SynthConfig(seed=2, snr_db=10.0))
    s = client.post("/api/recordings", files={"file": ("r.npz", recording_to_npz_bytes(rec))}).json()
    assert s["ground_truth"] is None
    r = client.post("/api/localize", json={"recording_id": s["recording_id"]}).json()
    assert r["status"] == "DETECTED"
    assert np.linalg.norm(np.array(r["estimate_m"]) - np.array(truth["source_m"])) < 1.0


def test_noise_only_has_no_estimate_over_api():
    s = client.post("/api/synth", json={"noise_only": True, "seed": 1}).json()
    r = client.post("/api/localize", json={"recording_id": s["recording_id"]}).json()
    assert r["status"] in ("NO_DETECTION", "INSUFFICIENT_DATA") and r["estimate_m"] is None


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"garbage", "BAD_FILE_FORMAT"),
        (b"\0" * (33 * 1024 * 1024), "FILE_TOO_LARGE"),
    ],
)
def test_bad_uploads_give_typed_422(payload, code):
    r = client.post("/api/recordings", files={"file": ("x.npz", payload)})
    # oversize bodies are refused before parsing with 413; everything else is a typed 422
    assert r.status_code == (413 if code == "FILE_TOO_LARGE" else 422) and r.json()["code"] == code


def test_parameter_bounds_enforced():
    assert client.post("/api/synth", json={"depth_m": -1}).status_code == 422
    assert client.post("/api/synth", json={"noise_type": "bogus"}).status_code == 422
    assert client.post("/api/synth", json={"snr_db": 1e9}).status_code == 422
    s = client.post("/api/synth", json={}).json()
    bad = client.post(
        "/api/localize", json={"recording_id": s["recording_id"], "band_low_hz": 900, "band_high_hz": 100}
    )
    assert bad.json()["status"] == "INVALID_INPUT" or bad.status_code == 422


def test_unknown_ids_404_without_internals():
    assert client.get("/api/results/nope").status_code == 404
    assert client.post("/api/localize", json={"recording_id": "nope"}).status_code == 404
    assert client.get("/api/recordings/nope/channel/0").status_code == 404


def test_cross_origin_post_refused_same_origin_allowed():
    r = client.post("/api/synth", json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN_ORIGIN"
    ok = client.post("/api/synth", json={}, headers={"Origin": "http://127.0.0.1:8765"})
    assert ok.status_code == 200


def test_security_headers_and_no_cors():
    r = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_internal_errors_do_not_leak(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret path /Users/x/internal")

    monkeypatch.setattr(appmod, "localize", boom)
    c = TestClient(appmod.app, raise_server_exceptions=False, headers={"host": "127.0.0.1:8765"})
    s = c.post("/api/synth", json={}).json()
    r = c.post("/api/localize", json={"recording_id": s["recording_id"]})
    assert r.status_code == 500 and "secret" not in r.text and r.json()["code"] == "INTERNAL_ERROR"


def test_channel_endpoint_returns_decimated_waveform_and_spectrum():
    s = client.post("/api/synth", json={"seed": 4}).json()
    c = client.get(f"/api/recordings/{s['recording_id']}/channel/2?max_points=500").json()
    assert 400 <= len(c["t_s"]) <= 800 and len(c["min"]) == len(c["max"]) == len(c["t_s"])
    assert len(c["freq_hz"]) == len(c["magnitude"]) > 10
    assert client.get(f"/api/recordings/{s['recording_id']}/channel/99").status_code == 404
