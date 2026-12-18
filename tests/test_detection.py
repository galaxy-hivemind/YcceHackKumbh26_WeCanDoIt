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


@needs_model
def test_sec018_too_low_sample_rate_is_not_scored():
    rec, _ = generate(
        SynthConfig(snr_db=15.0, seed=4, fs_hz=2500.0, band_hz=(40.0, 800.0), source_band_hz=(60.0, 600.0))
    )
    rec.fs_hz = 1500.0
    out = analyze(rec, Detector.load(), mode="recall")
    # 1.5 kHz cannot carry the 40-800 Hz band: refused by input validation or by the domain check, never scored
    assert out["verdict"] in ("INVALID_INPUT", "INSUFFICIENT_DATA"), out["verdict"]


def test_sec019_negative_verdicts_carry_the_absence_caveat():
    rec, _ = generate(SynthConfig(seed=9, noise_only=True))
    out = analyze(rec, None, mode="recall")
    assert out["verdict"] == "NO_CANDIDATE" and "not evidence that nobody is there" in out["headline"]


@needs_model
@pytest.mark.parametrize("scale", [1e-100, 1e-150, 1e-200, 1e-300])
def test_sec022_tiny_amplitudes_are_never_scored_and_output_is_valid_json(scale):
    rec, _ = generate(SynthConfig(snr_db=20.0, seed=3))
    rec.data = rec.data * scale
    out = analyze(rec, Detector.load(), mode="recall")  # a real model, so the guard is what decides
    json.dumps(out, allow_nan=False)  # raises if any NaN/inf escaped
    assert out["verdict"] == "INSUFFICIENT_DATA", (scale, out["verdict"], out["headline"])


@needs_model
def test_sec022_degenerate_beam_guard_gives_a_named_verdict():
    rec, _ = generate(SynthConfig(snr_db=20.0, seed=3))
    rec.data = rec.data * 1e-150
    out = analyze(rec, Detector.load(), mode="recall")
    assert out["verdict"] == "INSUFFICIENT_DATA" and "degenerate" in out["headline"]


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


# ---- regression tests for the ITERATION_002 QA pass (QA-010..020) ----
from subsurface.detection.analyze import extract  # noqa: E402


def _hand_detector():
    return Detector(
        mean=np.zeros(17), std=np.ones(17), w=np.zeros(17), b=0.0, threshold=0.9, meta={}, threshold_sensitive=0.6,
        bin_edges=np.array([0.3, 0.5]), bin_strict=np.array([0.91, 0.81, 0.71]),
        bin_sensitive=np.array([0.61, 0.51, 0.41]), bin_recall=np.array([0.31, 0.21, 0.11]),
    )  # fmt: skip


@pytest.mark.parametrize(
    "mode,c,expected",
    [
        ("strict", 0.1, 0.91), ("strict", 0.4, 0.81), ("strict", 0.9, 0.71),
        ("sensitive", 0.1, 0.61), ("sensitive", 0.4, 0.51), ("sensitive", 0.9, 0.41),
        ("recall", 0.1, 0.31), ("recall", 0.4, 0.21), ("recall", 0.9, 0.11),
        ("recall", 0.3, 0.21), ("recall", 0.5, 0.11),  # bin edges belong to the upper bin
    ],
)  # fmt: skip
def test_qa013_threshold_for_uses_the_right_table_and_bin(mode, c, expected):
    assert _hand_detector().threshold_for(mode, c) == pytest.approx(expected)


def test_qa013_threshold_for_without_strength_falls_back_to_global_thresholds():
    d = _hand_detector()
    assert d.threshold_for("strict", None) == 0.9 and d.threshold_for("sensitive", None) == 0.6


def test_qa013_l2_shrinks_the_weights_and_separable_data_stays_finite():
    rng = np.random.default_rng(0)
    X = np.vstack([rng.normal(-3, 1, (60, 17)), rng.normal(3, 1, (60, 17))])  # perfectly separable
    y = np.r_[np.zeros(60), np.ones(60)]
    weak, strong = fit_logreg(X, y, l2=0.01), fit_logreg(X, y, l2=100.0)
    assert np.all(np.isfinite(weak.w)) and np.all(np.isfinite(strong.w))
    assert np.linalg.norm(strong.w) < 0.5 * np.linalg.norm(weak.w)
    assert (strong.score(X)[60:] > 0.5).all() and (strong.score(X)[:60] < 0.5).all()


def _fake_bank(monkeypatch):
    n = 20
    folds = np.tile(np.arange(1, 6), 4)
    role = np.array(["knock", "knock", "clutter", "clutter"] * 5)
    rng = np.random.default_rng(1)
    clips = rng.standard_normal((n, 20000)).astype(np.float32)
    bank = {"clips": clips, "category": np.array([f"fold{f}" for f in folds]), "fold": folds, "role": role}
    monkeypatch.setattr(ds, "_bank", bank)
    monkeypatch.setattr(ds, "bank_available", lambda: True)


@pytest.mark.parametrize("split,folds", [("train", {1, 2, 3}), ("tune", {4}), ("test", {5})])
def test_qa014_each_split_only_draws_its_own_esc50_folds(monkeypatch, split, folds):
    _fake_bank(monkeypatch)
    seen = set()
    for seed in range(40):
        for kind in ("knock_real", "decoy_clutter"):
            c = ds.make_case(kind, seed, split)
            if c.truth.get("class"):
                seen.add(int(str(c.truth["class"]).removeprefix("fold")))
    assert seen and seen <= folds, (split, seen)


def _knock_with_hum(seed=3):
    rec, _ = generate(SynthConfig(snr_db=0.0, seed=seed, noise_type="generator"))
    return rec


def test_qa014_line_suppression_is_reported_and_keeps_the_localization_accurate():
    rec, truth = generate(SynthConfig(snr_db=0.0, seed=3, noise_type="generator"))
    ex = extract(rec, ground_truth=truth["source_m"])
    assert ex.lines_hz, "a coherent generator hum must be detected as narrow lines"
    out = analyze(rec, None, ground_truth=truth["source_m"])
    assert out["suppressed_lines_hz"] and out["tests"][0]["name"] == "narrowband_lines"
    assert ex.localization.status == "DETECTED" and ex.localization.error_m < 1.5


@needs_model
def test_qa013_modes_use_different_thresholds_on_the_same_recording():
    c = ds.make_case("knock_synth", 3, "test", snr_db=-5.0, background=False)
    det = Detector.load()
    ex = extract(c.rec)
    thr = {m: analyze_decide(ex, det, m)["detector"]["threshold"] for m in ("strict", "sensitive", "recall")}
    assert thr["strict"] > thr["sensitive"] > thr["recall"], thr


from subsurface.detection.analyze import decide as analyze_decide  # noqa: E402


@needs_model
def test_qa013_strict_mode_rejects_most_esc50_clutter():
    det = Detector.load()
    hits = [
        analyze(ds.make_case("decoy_clutter", s, "test").rec, det, mode="strict")["verdict"] == "CANDIDATE"
        for s in range(20)
    ]
    # held-out strict false-alarm rate is 3% (12/400); a loose bound for 20 cases, not a tuned claim
    assert sum(hits) <= 3, hits


def test_qa014_json_safe_is_applied_end_to_end(monkeypatch):
    import subsurface.detection.analyze as A

    real = A.localize

    def nan_localize(rec, cfg=None, ground_truth=None):
        res = real(rec, cfg, ground_truth=ground_truth)
        res.normalized_residual = float("nan")
        return res

    monkeypatch.setattr(A, "localize", nan_localize)
    rec, _ = generate(SynthConfig(snr_db=15.0, seed=3))
    out = analyze(rec, None, mode="recall")
    text = json.dumps(out, allow_nan=False)  # fails if a NaN escaped
    assert "NaN" not in text and out["localization"]["normalized_residual"] is None


def test_qa015_bad_arguments_raise_typed_errors():
    rec, _ = generate(SynthConfig(seed=2))
    for bad_mode in ("bogus", None):
        with pytest.raises(E.InputValidationError) as ei:
            analyze(rec, None, mode=bad_mode)
        assert ei.value.code == E.BAD_PARAMETER
    for bad_gt in ([1, 2], "abc", [1, 2, float("nan")]):
        with pytest.raises(E.InputValidationError):
            analyze(rec, None, ground_truth=bad_gt)


def test_qa016_very_short_recordings_are_not_scored():
    rec, _ = generate(SynthConfig(snr_db=15.0, seed=3, duration_s=4.0))
    rec.data = rec.data[:, : int(0.5 * rec.fs_hz)]
    out = analyze(rec, None, mode="recall")
    assert out["verdict"] == "INSUFFICIENT_DATA" and "only 0.50 s" in out["headline"]


def test_qa017_missing_bank_has_its_own_error_code(monkeypatch):
    monkeypatch.setattr(ds, "bank_available", lambda: False)
    r = client.post("/api/synth", json={"scenario": "knock_real", "seed": 1})
    assert r.status_code == 422 and r.json()["code"] == E.BANK_MISSING


def test_qa013_analyze_busy_returns_503_and_does_not_leak_slots():
    import subsurface.api.app as api_app

    rid = client.post("/api/synth", json={"scenario": "noise_only", "seed": 1}).json()["recording_id"]
    for _ in range(2):
        assert api_app._localize_slots.acquire(blocking=False)
    try:
        r = client.post("/api/analyze", json={"recording_id": rid})
        assert r.status_code == 503 and r.json()["detail"]["code"] == "BUSY"
    finally:
        api_app._localize_slots.release()
        api_app._localize_slots.release()
    assert client.post("/api/analyze", json={"recording_id": rid}).status_code == 200


@needs_model
def test_qa013_uploaded_file_goes_through_analyze_with_events_and_timeline():
    from subsurface.localization.types import recording_to_npz_bytes

    c = ds.make_case("knock_synth", 3, "test", snr_db=-3.0, background=False)
    up = client.post("/api/recordings", files={"file": ("r.npz", recording_to_npz_bytes(c.rec))}).json()
    out = client.post("/api/analyze", json={"recording_id": up["recording_id"], "mode": "recall"}).json()
    assert out["verdict"] == "CANDIDATE"
    assert len(out["events"]) >= 2 and all({"t_s", "strength"} <= set(e) for e in out["events"])
    t = out["timeline"]
    assert len(t["t_s"]) == len(t["energy"]) > 50 and max(t["energy"]) == pytest.approx(1.0)


@needs_model
def test_qa013_knock_real_scenario_over_the_api():
    r = client.post("/api/synth", json={"scenario": "knock_real", "seed": 2, "snr_db": -3})
    assert r.status_code == 200 and r.json()["ground_truth"]["source_m"] is not None
    body = client.post("/api/analyze", json={"recording_id": r.json()["recording_id"], "mode": "recall"}).json()
    assert body["verdict"] in ("CANDIDATE", "NO_CANDIDATE") and body["detector"]["mode"] == "recall"


# ---- regression tests for the ITERATION_002 security re-test (SEC-026..031) ----
@pytest.mark.parametrize("fs", [44100.0, 48000.0])
def test_sec028_realistic_sample_rates_are_resampled_to_4khz(fs):
    rec, _ = generate(SynthConfig(snr_db=15.0, seed=4))
    n = int(round(rec.data.shape[1] * fs / rec.fs_hz))
    t_old = np.arange(rec.data.shape[1]) / rec.fs_hz
    t_new = np.arange(n) / fs
    data = np.array([np.interp(t_new, t_old, ch) for ch in rec.data])
    rec2 = type(rec)(fs, rec.sensors, data, rec.units, rec.meta)
    out = analyze(rec2, None, mode="recall")
    t = next(t for t in out["tests"] if t["name"] == "inside_training_domain")
    assert f"resampled from {fs:g} Hz" in t["detail"] and not t["decisive"]
    assert out["localization"]["status"] == "DETECTED"


def test_sec026_missing_bank_gives_bank_missing_for_every_scenario(monkeypatch, tmp_path):
    monkeypatch.setattr(ds, "_bank", None)
    monkeypatch.setattr(ds, "BANK_PATH", tmp_path / "absent.npz")
    for seed in range(8):  # knock_synth only needs the bank for some seeds: all must be typed, never a bare crash
        r = client.post("/api/synth", json={"scenario": "knock_synth", "seed": seed})
        assert r.status_code == 200 or r.json()["code"] == E.BANK_MISSING, (seed, r.text[:120])


def test_sec027_unusual_wave_speed_is_named_in_the_headline():
    from subsurface.localization.tdoa import TdoaConfig

    rec, _ = generate(SynthConfig(snr_db=15.0, seed=3))
    out = analyze(rec, None, LocalizeConfig(tdoa=TdoaConfig(v_prior=(7000.0, 300.0))), mode="recall")
    row = next(t for t in out["tests"] if t["name"] == "inside_training_domain")
    assert "wave speed 7000 m/s" in row["detail"] and not row["passed"] and not row["decisive"]


@needs_model
def test_sec027_headline_carries_the_caution_when_a_verdict_is_given_outside_the_evaluated_conditions():
    from subsurface.localization.tdoa import TdoaConfig

    c = ds.make_case("knock_synth", 3, "test", snr_db=0.0, background=False)
    cfg = LocalizeConfig(tdoa=TdoaConfig(v_prior=(3400.0, 300.0)))  # inside the range: no caution
    assert "Caution" not in analyze(c.rec, Detector.load(), cfg, mode="recall")["headline"]
    cfg = LocalizeConfig(tdoa=TdoaConfig(v_prior=(2800.0, 300.0)))
    rec = c.rec
    rec.sensors = rec.sensors[:]  # unchanged layout; force a note via a short record instead
    rec.data = rec.data[:, : int(1.5 * rec.fs_hz)]  # 1.5 s: allowed but outside the 2-10 s range
    out = analyze(rec, Detector.load(), cfg, mode="recall")
    if out["verdict"] in ("CANDIDATE", "NO_CANDIDATE"):
        assert "Caution: outside the evaluated conditions" in out["headline"]


def test_sec031_json_safe_handles_numpy_values():
    out = _json_safe({"a": np.float32(1.5), "b": np.array([1.0, np.nan]), "c": np.float64("inf"), "d": np.int64(3)})
    assert out == {"a": 1.5, "b": [1.0, None], "c": None, "d": 3}
    json.dumps(out, allow_nan=False)


def test_sec029_cache_fingerprint_changes_when_the_clip_bank_changes(monkeypatch, tmp_path):
    bank = tmp_path / "bank.npz"
    monkeypatch.setattr(dcache, "BANK_FILE", bank)
    absent = dcache.code_fingerprint()
    bank.write_bytes(b"clips v1")
    v1 = dcache.code_fingerprint()
    assert v1 == dcache.code_fingerprint() and v1 != absent  # stable, and sensitive to the bank
    bank.write_bytes(b"clips v2")
    assert dcache.code_fingerprint() != v1
