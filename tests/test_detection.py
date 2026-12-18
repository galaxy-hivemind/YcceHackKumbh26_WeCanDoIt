"""ITERATION_002: knock detector, line suppression, beamforming, verdicts and API (ground-truth based)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy import signal as sps

from subsurface import errors as E
from subsurface.api.app import app
from subsurface.detection import dataset as ds
from subsurface.detection.analyze import analyze, beamform, suppress_lines
from subsurface.detection.detector import MODEL_PATH, Detector, fit_logreg
from subsurface.detection.features import FEATURE_NAMES_V2, character_features, comb_score
from subsurface.localization.pipeline import localize
from subsurface.localization.synth import SynthConfig, default_sensors, generate

FS, BAND = 4000.0, (40.0, 800.0)
needs_model = pytest.mark.skipif(
    not MODEL_PATH.is_file(), reason="run scripts/train_detector.py first (git-ignored weights)"
)
client = TestClient(app, headers={"host": "127.0.0.1:8765"})


def test_features_separate_a_tone_from_an_impulse_train():
    t = np.arange(16000) / FS
    tone = np.sin(2 * np.pi * 100 * t) + 0.5 * np.sin(2 * np.pi * 200 * t)
    imp = np.zeros(16000)
    imp[[2000, 6500, 11000, 14500]] = 1.0
    imp = np.convolve(imp, np.exp(-np.arange(80) / 20.0), "same") + 0.01 * np.random.default_rng(0).standard_normal(
        16000
    )
    ft, fi = character_features(tone, FS, BAND), character_features(imp, FS, BAND)
    ix = {n: i for i, n in enumerate(FEATURE_NAMES_V2)}
    assert ft[ix["log_comb"]] > fi[ix["log_comb"]]  # harmonic tone has the stronger comb
    assert fi[ix["log_kurtosis"]] > ft[ix["log_kurtosis"]] + 0.5  # impulses are spikier
    assert fi[ix["log_burstiness"]] > ft[ix["log_burstiness"]]  # impulses are intermittent, a tone is stationary


def test_comb_score_finds_a_harmonic_comb_and_not_noise():
    t = np.arange(16000) / FS
    x = sum(np.cos(2 * np.pi * 60 * h * t) / h for h in range(1, 12)) + 0.1 * np.random.default_rng(1).standard_normal(
        16000
    )
    f, p = sps.welch(x, FS, nperseg=4096, noverlap=2048)
    score, f0 = comb_score(p, f, BAND)
    assert score > 20 and min(abs(f0 - 60), abs(f0 - 30), abs(f0 - 120)) < 1.0  # fundamental or its sub/octave
    f, p = sps.welch(np.random.default_rng(2).standard_normal(16000), FS, nperseg=4096, noverlap=2048)
    assert comb_score(p, f, BAND)[0] < 6


def test_suppress_lines_removes_a_hum_but_keeps_broadband_content():
    rng = np.random.default_rng(3)
    t = np.arange(16000) / FS
    sig = rng.standard_normal((8, 16000))
    hum = sum(np.cos(2 * np.pi * 100 * h * t + h) for h in range(1, 6))[None, :] * 30.0
    out, lines = suppress_lines(sig + hum, FS)
    assert len(lines) >= 4 and any(abs(v - 100) < 3 for v in lines)
    f = np.fft.rfftfreq(16000, 1 / FS)
    k = int(np.argmin(np.abs(f - 200)))
    before = np.abs(np.fft.rfft((sig + hum)[0])) ** 2
    after = np.abs(np.fft.rfft(out[0])) ** 2
    assert after[k - 2 : k + 3].max() < 1e-2 * before[k - 2 : k + 3].max()  # more than 20 dB down at the line
    assert np.corrcoef(out[0], sig[0])[0, 1] > 0.9  # the broadband signal survives


def test_pure_noise_has_no_lines():
    assert suppress_lines(np.random.default_rng(4).standard_normal((8, 16000)), FS)[1] == []


def test_beamform_aligns_known_delays():
    pos = np.array([s.position_m for s in default_sensors()])
    src, v, n = np.array([3.0, -2.0, -5.0]), 3000.0, 4000
    pulse = np.zeros(n)
    pulse[1500] = 1.0
    pulse = np.convolve(pulse, np.hanning(21), "same")
    spec, f = np.fft.rfft(pulse), np.fft.rfftfreq(n, 1 / FS)
    d = np.linalg.norm(pos - src, axis=1)
    x = np.array([np.fft.irfft(spec * np.exp(-2j * np.pi * f * di / v), n) for di in d])
    b = beamform(x, pos, src, v, FS)
    # each channel has amplitude ~ pulse peak; coherent mean keeps it (the aligned pulse is not smeared)
    assert np.max(np.abs(b)) > 0.95 * np.max(np.abs(pulse))
    wrong = beamform(x, pos, src + np.array([8.0, 8.0, 0.0]), v, FS)
    assert np.max(np.abs(wrong)) < 0.7 * np.max(np.abs(b))  # steering at the wrong place smears it


def test_detector_roundtrip_and_rejects_bad_files(tmp_path):
    rng = np.random.default_rng(5)
    X = rng.standard_normal((200, len(FEATURE_NAMES_V2)))
    y = (X[:, 0] + 0.5 * X[:, 1] > 0).astype(float)
    det = fit_logreg(X, y, l2=1.0)
    assert np.mean((det.score(X) > 0.5) == (y > 0.5)) > 0.95  # learns a known linear rule
    det.threshold, det.threshold_sensitive = 0.9, 0.7
    p = tmp_path / "m.npz"
    det.save(p)
    det2 = Detector.load(p)
    assert np.allclose(det2.score(X), det.score(X)) and det2.threshold_sensitive == 0.7
    np.savez(
        tmp_path / "bad.npz",
        mean=np.zeros(3),
        std=np.ones(3),
        w=np.zeros(3),
        b=0.0,
        threshold=0.5,
        threshold_sensitive=0.4,
        names=np.array(["a", "b", "c"]),
        meta=np.array("x"),
    )
    with pytest.raises(E.InputValidationError):
        Detector.load(tmp_path / "bad.npz")
    (tmp_path / "junk.npz").write_bytes(b"not a zip")
    with pytest.raises(E.InputValidationError):
        Detector.load(tmp_path / "junk.npz")
    big = tmp_path / "big.npz"
    big.write_bytes(b"0" * 70_000)
    with pytest.raises(E.InputValidationError):
        Detector.load(big)


@pytest.mark.skipif(not ds.bank_available(), reason="run scripts/build_clip_bank.py first")
def test_dataset_cases_are_deterministic_and_labelled():
    a, b = ds.make_case("decoy_generator", 7, "test"), ds.make_case("decoy_generator", 7, "test")
    assert np.array_equal(a.rec.data, b.rec.data) and a.label == 0
    k = ds.make_case("knock_synth", 7, "test", snr_db=-6.0, background=False)
    assert k.label == 1 and k.truth["source_m"][2] < 0 and "background" not in k.truth
    assert ds.make_case("noise_only", 1, "test").truth["source_m"] is None


@needs_model
def test_noise_only_and_generator_decoys_are_never_candidates():
    det = Detector.load()
    for kind in ("noise_only", "decoy_generator"):
        for seed in range(12):
            out = analyze(ds.make_case(kind, seed, "test").rec, det, mode="sensitive")
            assert out["verdict"] != "CANDIDATE", (kind, seed, out["headline"])


@needs_model
def test_clear_knock_in_noise_is_a_candidate_near_truth():
    det = Detector.load()
    ok = 0
    for seed in range(10):
        c = ds.make_case("knock_synth", seed, "test", snr_db=-3.0, background=False)
        out = analyze(c.rec, det, ground_truth=c.truth["source_m"], mode="sensitive")
        if out["verdict"] == "CANDIDATE":
            ok += 1
            assert out["localization"]["error_m"] < 1.5
    assert ok >= 8, ok  # recall on clear knocks in plain noise (synthetic; not a claim about real data)


def test_analysis_reuses_localization_unchanged_when_no_lines():
    rec, _ = generate(SynthConfig(snr_db=0.0, seed=11))
    out = analyze(rec, None)
    if not out["suppressed_lines_hz"]:
        assert out["localization"]["estimate_m"] == localize(rec).estimate_m
    assert out["verdict"] == "INSUFFICIENT_DATA" and "model" in out["headline"]


def test_invalid_recording_gives_invalid_input_verdict():
    rec, _ = generate(SynthConfig(seed=2))
    rec.data[0, 5] = np.nan
    assert analyze(rec, None)["verdict"] == "INVALID_INPUT"


def test_api_scenarios_and_analyze():
    r = client.post("/api/synth", json={"scenario": "noise_only", "seed": 3})
    assert r.status_code == 200 and r.json()["ground_truth"]["source_m"] is None
    rid = r.json()["recording_id"]
    a = client.post("/api/analyze", json={"recording_id": rid, "mode": "strict"})
    assert a.status_code == 200
    body = a.json()
    assert body["verdict"] != "CANDIDATE"
    assert {"tests", "events", "localization", "notice"} <= set(body)
    assert client.post("/api/analyze", json={"recording_id": rid, "mode": "bogus"}).status_code == 422
    assert client.post("/api/analyze", json={"recording_id": "nope"}).status_code in (404, 422)
    assert client.post("/api/synth", json={"scenario": "not_a_scenario"}).status_code == 422


@needs_model
def test_api_buried_knock_scenario_end_to_end():
    r = client.post("/api/synth", json={"scenario": "knock_synth", "seed": 1, "snr_db": -3})
    assert r.status_code == 200 and r.json()["ground_truth"]["source_m"][2] < 0
    a = client.post("/api/analyze", json={"recording_id": r.json()["recording_id"], "mode": "sensitive"}).json()
    assert a["detector"] is not None and 0 <= a["detector"]["score"] <= 1
    assert any(t["name"] == "impulsive_intermittent_source" for t in a["tests"])


# ---- regression tests for the ITERATION_002 security review (SEC-018, 019, 021, 022, 023) ----
import json  # noqa: E402

from subsurface.detection import cache as dcache  # noqa: E402
from subsurface.detection.analyze import _json_safe  # noqa: E402
from subsurface.localization.pipeline import LocalizeConfig  # noqa: E402


def test_sec018_other_band_is_out_of_domain_and_never_a_candidate():
    rec, _ = generate(SynthConfig(snr_db=20.0, seed=3))
    out = analyze(rec, None, LocalizeConfig(band_hz=(100.0, 1500.0)), mode="recall")
    assert out["verdict"] == "INSUFFICIENT_DATA" and "validated domain" in out["headline"]
    t = next(t for t in out["tests"] if t["name"] == "inside_training_domain")
    assert t["decisive"] and not t["passed"]


def test_sec018_other_sample_rate_is_resampled_and_flagged():
    rec, _ = generate(SynthConfig(snr_db=15.0, seed=4, fs_hz=8000.0))
    out = analyze(rec, None, mode="recall")
    t = next(t for t in out["tests"] if t["name"] == "inside_training_domain")
    assert "resampled from 8000 Hz" in t["detail"] and not t["decisive"]
    assert out["localization"]["status"] == "DETECTED"  # localization still works after the resample


def test_sec018_too_low_sample_rate_is_not_scored():
    rec, _ = generate(
        SynthConfig(snr_db=15.0, seed=4, fs_hz=2500.0, band_hz=(40.0, 800.0), source_band_hz=(60.0, 600.0))
    )
    rec.fs_hz = 1500.0
    assert analyze(rec, None)["verdict"] != "CANDIDATE"


def test_sec019_negative_verdicts_carry_the_absence_caveat():
    out = analyze(ds.make_case("noise_only", 5, "test").rec, None, mode="recall") if ds.bank_available() else None
    rec, _ = generate(SynthConfig(seed=9, noise_only=True))
    out = analyze(rec, None, mode="recall")
    assert out["verdict"] == "NO_SURVIVOR_SIGNAL" and "not evidence that nobody is there" in out["headline"]


@pytest.mark.parametrize("scale", [1e-100, 1e-200, 1e-300])
def test_sec022_tiny_amplitudes_do_not_crash_and_output_is_valid_json(scale):
    rec, _ = generate(SynthConfig(snr_db=20.0, seed=3))
    rec.data = rec.data * scale
    out = analyze(rec, None, mode="recall")
    json.dumps(out, allow_nan=False)  # raises if any NaN/inf escaped
    assert out["verdict"] != "CANDIDATE"


def test_sec022_json_safe_maps_nan_and_inf_to_none():
    assert _json_safe({"a": float("nan"), "b": [float("inf"), 1.0], "c": {"d": -float("inf")}}) == {
        "a": None,
        "b": [None, 1.0],
        "c": {"d": None},
    }


def test_sec022_features_are_scale_invariant():
    x = np.random.default_rng(0).standard_normal(16000)
    a = character_features(x, FS, BAND)
    assert np.allclose(a, character_features(x * 1e-150, FS, BAND), rtol=1e-6, atol=1e-9)
    assert np.all(np.isfinite(a))


def _bank_file(path, drop_fold=None):
    n = 10
    folds = np.tile(np.arange(1, 6), 2)
    role = np.array(["knock"] * 5 + ["clutter"] * 5)
    keep = np.ones(n, bool) if drop_fold is None else folds != drop_fold
    np.savez(
        path,
        clips=np.zeros((n, 20000), np.float32)[keep],
        category=np.array(["x"] * n)[keep],
        fold=folds[keep],
        role=role[keep],
        fs=np.float64(4000),
    )


def test_sec023_bank_is_validated(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, "_bank", None)
    p = tmp_path / "bank.npz"
    monkeypatch.setattr(ds, "BANK_PATH", p)
    p.write_bytes(b"junk")
    with pytest.raises(E.InputValidationError):
        ds.load_bank()
    _bank_file(p, drop_fold=5)
    monkeypatch.setattr(ds, "_bank", None)
    with pytest.raises(E.InputValidationError, match="fold 5"):
        ds.load_bank()


def test_sec021_cache_roundtrip_and_refusals(tmp_path, monkeypatch):
    rows = [
        (1, "knock_synth", "DETECTED", np.arange(16, dtype=np.float32), -5.0, "synthetic_taps", 0.3),
        (0, "noise_only", "NO_DETECTION", None, None, None, None),
    ]
    p = tmp_path / "c.npz"
    dcache.save_cases(p, rows, rows)
    tr, tu = dcache.load_cases(p, 2, 2)
    assert (
        tr[0][3].tolist() == list(range(16)) and tr[1][3] is None and tr[1][6] is None and tu[0][5] == "synthetic_taps"
    )
    with pytest.raises(ValueError, match="different n-train"):
        dcache.load_cases(p, 3, 2)
    monkeypatch.setattr(dcache, "code_fingerprint", lambda: "other")
    with pytest.raises(ValueError, match="different code"):
        dcache.load_cases(p, 2, 2)
