"""Tests added for the QA findings QA-001..007 (ITERATION_001)."""

import itertools

import numpy as np
import pytest

from subsurface import errors as E
from subsurface.localization.gccphat import gcc_phat
from subsurface.localization.pipeline import LocalizeConfig, localize
from subsurface.localization.synth import SynthConfig, default_sensors, generate
from subsurface.localization.tdoa import TdoaConfig, solve_tdoa
from subsurface.localization.types import Recording, Sensor
from subsurface.signal.filters import bandpass_zero_phase
from subsurface.signal.qc import channel_qc

from test_gccphat import BAND, FS, _pair

# ---------------------------------------------------------------- QA-001: error vs SNR (criterion 2)


@pytest.mark.parametrize("snr,max_median,min_frac", [(10.0, 0.05, 0.95), (5.0, 0.06, 0.9), (0.0, 0.1, 0.8)])
def test_gcc_phat_accuracy_at_snr(snr, max_median, min_frac):
    """Delay error in samples over 4 delays x 15 seeds. Acceptance: within 0.1 sample at SNR >= +10 dB."""
    errs = []
    for d in (0.00071, -0.00271, 0.00413, -0.0067):
        for seed in range(15):
            xi, xj = _pair(d, snr, seed)
            errs.append(abs(gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01).tau_s - d) * FS)
    e = np.array(errs)
    assert np.median(e) < max_median
    assert np.mean(e < 0.1) >= min_frac


def test_gcc_phat_error_is_monotone_in_snr():
    med = {}
    for snr in (-10.0, 0.0, 10.0):
        e = []
        for seed in range(15):
            xi, xj = _pair(0.00271, snr, seed)
            e.append(abs(gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01).tau_s - 0.00271))
        med[snr] = np.median(e)
    assert med[10.0] < med[0.0] < med[-10.0]


# ---------------------------------------------------------------- QA-003: below-surface constraint


def test_refinement_never_returns_a_source_above_the_surface():
    """Exact delays from an AIRBORNE point (z = +3): the solver must stay at or below the allowed depth."""
    pos = np.array([s.position_m for s in default_sensors()])
    src = np.array([2.0, -3.0, 3.0])
    pairs = list(itertools.combinations(range(len(pos)), 2))
    d = np.linalg.norm(pos - src, axis=1)
    tau = np.array([(d[i] - d[j]) / 3000.0 for i, j in pairs])
    cfg = TdoaConfig()
    sol = solve_tdoa(pos, pairs, tau, np.full(len(pairs), 1e-5), cfg)
    assert sol.position[2] <= -cfg.z_min_depth_m + 1e-9, sol.position


def test_coplanar_array_is_detected_and_below_surface():
    sensors = [Sensor(s.id, (s.position_m[0], s.position_m[1], 0.0)) for s in default_sensors()]
    for seed in (2, 5):
        rec, gt = generate(SynthConfig(sensors=sensors, snr_db=20.0, seed=seed, source_m=(1.0, 2.0, -4.0)))
        r = localize(rec, ground_truth=gt["source_m"])
        assert any("COPLANAR_ARRAY" in w for w in r.warnings)
        assert r.status == "DETECTED"  # unconditional: a vacuous pass is not allowed
        assert r.estimate_m[2] < 0
        assert r.error_m < 2.0


# ---------------------------------------------------------------- QA-004: PSR gate and min_pairs


def test_noise_only_is_stopped_by_the_psr_gate_itself():
    rec, _ = generate(SynthConfig(seed=11, noise_only=True))
    r = localize(rec)
    cfg = LocalizeConfig()
    assert r.status == "NO_DETECTION" and r.estimate_m is None
    assert f"PSR >= {cfg.psr_min}" in r.reasons[0] and f"at least {cfg.min_pairs} required" in r.reasons[0]
    assert cfg.psr_min >= 5.0 and cfg.min_pairs >= 6  # thresholds are pinned, not silently relaxed


def test_too_few_coherent_pairs_is_no_detection_not_a_guess():
    """Only 3 channels carry the source; the other 5 are independent noise -> 3 coherent pairs < min_pairs."""
    rec, _ = generate(SynthConfig(seed=4, snr_db=20.0))
    rng = np.random.default_rng(99)
    d = rec.data.copy()
    d[3:] = rng.standard_normal(d[3:].shape) * d[:3].std()
    r = localize(Recording(rec.fs_hz, rec.sensors, d))
    assert r.status == "NO_DETECTION" and r.estimate_m is None
    assert "required" in r.reasons[0]


# ---------------------------------------------------------------- QA-006: filter and QC


def test_bandpass_is_zero_phase():
    """Output must not be shifted in time: cross-correlation of input and output peaks at lag 0.

    A causal (forward-only) filter delays in-band content by its group delay (several samples here)."""
    rng = np.random.default_rng(1)
    n = 8000
    spec = rng.standard_normal(n // 2 + 1) + 1j * rng.standard_normal(n // 2 + 1)
    f = np.fft.rfftfreq(n, 1 / FS)
    spec[(f < 100) | (f > 500)] = 0
    x = np.fft.irfft(spec, n)  # in-band noise
    y = bandpass_zero_phase(x, FS, 40.0, 800.0)
    xc = np.fft.irfft(np.fft.rfft(y) * np.conj(np.fft.rfft(x)), n)
    lag = int(np.argmax(xc))
    lag = lag - n if lag > n // 2 else lag
    assert lag == 0, lag


def test_bandpass_attenuates_out_of_band_and_keeps_in_band():
    t = np.arange(8000) / FS
    low, mid, high = (np.sin(2 * np.pi * f * t) for f in (5.0, 200.0, 1800.0))
    y = bandpass_zero_phase(low + mid + high, FS, 40.0, 800.0)
    core = slice(1000, -1000)
    assert np.std(y[core] - mid[core]) < 0.05


def test_qc_flags_clipping_flatline_and_psd_ratio():
    rng = np.random.default_rng(0)
    clip = np.clip(rng.standard_normal(8000) * 5, -1, 1)
    flat = np.zeros(8000)
    ok = rng.standard_normal(8000)
    q = channel_qc(np.stack([clip, flat, ok]), FS, BAND)
    assert "CLIPPING_SUSPECTED" in q[0]["flags"] and q[0]["usable"]
    assert "FLATLINE" in q[1]["flags"] and not q[1]["usable"]
    assert q[2]["flags"] == []
    assert abs(q[2]["band_psd_ratio_db"]) < 1.5  # white noise: in-band PSD ~ out-of-band PSD
    shaped = bandpass_zero_phase(rng.standard_normal(8000), FS, 100.0, 500.0)
    assert channel_qc(shaped[None, :], FS, BAND)[0]["band_psd_ratio_db"] > 10.0


# ---------------------------------------------------------------- QA-007: result schema and error codes over HTTP

RESULT_KEYS = {
    "status": str,
    "reasons": list,
    "warnings": list,
    "qc": list,
    "pair_delays": list,
    "versions": dict,
    "config": dict,
    "runtime_s": float,
    "input_hash": str,
    "result_id": str,
    "notice": str,
}


def test_result_json_schema_detected_and_not_detected():
    from fastapi.testclient import TestClient

    from subsurface.api import app as appmod

    c = TestClient(appmod.app, headers={"host": "127.0.0.1:8765"})
    for body in ({"seed": 1, "snr_db": 0}, {"seed": 1, "noise_only": True}):
        s = c.post("/api/synth", json=body).json()
        r = c.post("/api/localize", json={"recording_id": s["recording_id"]}).json()
        for k, typ in RESULT_KEYS.items():
            assert isinstance(r[k], typ), (k, r.get(k))
        if r["status"] == "DETECTED":
            assert len(r["estimate_m"]) == 3 and r["estimate_m"][2] < 0
            assert len(r["covariance_m2"]) == 3 and all(len(row) == 3 for row in r["covariance_m2"])
            cr = r["credible_region"]
            assert len(cr["semi_axes_m"]) == 3 and cr["level"] == 0.9
            assert len(r["cloud"]["points_m"]) == len(r["cloud"]["weights"]) > 0
            assert abs(sum(r["cloud"]["weights"]) - 1.0) < 1e-6
        else:
            assert r["estimate_m"] is None and r["reasons"]


def _upload(c, data, fs=1000.0, pos=None):
    import io

    buf = io.BytesIO()
    pos = np.array([[0, 0, 0], [5, 0, 0], [0, 5, 0], [0, 0, 5]], float) if pos is None else pos
    np.savez(buf, data=data, fs=np.float64(fs), sensor_positions=pos)
    return c.post("/api/recordings", files={"file": ("r.npz", buf.getvalue())})


@pytest.mark.parametrize(
    "kwargs,code",
    [
        ({"data": np.zeros((3, 500)), "pos": np.zeros((3, 3)) + np.arange(3)[:, None]}, E.TOO_FEW_CHANNELS),
        ({"data": np.full((4, 500), np.nan)}, E.NON_FINITE_DATA),
        ({"data": np.ones((4, 500)), "fs": -5.0}, E.BAD_SAMPLE_RATE),
        ({"data": np.ones((4, 500)), "pos": np.zeros((4, 3))}, E.DUPLICATE_SENSORS),
        (
            {"data": np.ones((4, 500)), "pos": np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [np.inf, 0, 0]])},
            E.BAD_SENSOR_POSITION,
        ),
        ({"data": np.ones((5, 500))}, E.SHAPE_MISMATCH),
    ],
)
def test_error_codes_over_http(kwargs, code):
    from fastapi.testclient import TestClient

    from subsurface.api import app as appmod

    c = TestClient(appmod.app, headers={"host": "127.0.0.1:8765"})
    r = _upload(c, **kwargs)
    assert r.status_code == 422 and r.json()["code"] == code
