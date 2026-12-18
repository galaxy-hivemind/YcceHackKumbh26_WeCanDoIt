"""End-to-end behaviour of the localization pipeline against exact ground truth."""

import numpy as np

from subsurface.localization.consistency import reject_inconsistent
from subsurface.localization.pipeline import localize
from subsurface.localization.synth import SynthConfig, default_sensors, generate
from subsurface.localization.tdoa import TdoaConfig, solve_tdoa
from subsurface.localization.types import Recording, Sensor


def test_noise_free_recovery_within_1cm():
    """Acceptance criterion 1."""
    rec, gt = generate(SynthConfig(source_m=(3.0, -2.0, -5.0), snr_db=200.0, seed=1))
    r = localize(rec, ground_truth=gt["source_m"])
    assert r.status == "DETECTED"
    assert r.error_m < 0.01, r.error_m


def test_tdoa_solver_exact_on_exact_delays():
    pos = np.array([s.position_m for s in default_sensors()])
    src = np.array([-4.0, 5.0, -7.0])
    v = 3000.0
    import itertools

    pairs = list(itertools.combinations(range(len(pos)), 2))
    d = np.linalg.norm(pos - src, axis=1)
    tau = np.array([(d[i] - d[j]) / v for i, j in pairs])
    sol = solve_tdoa(pos, pairs, tau, np.full(len(pairs), 1e-5), TdoaConfig())
    assert np.linalg.norm(sol.position - src) < 1e-3
    assert abs(sol.velocity - v) < 1.0
    assert sol.chi2 < 1e-6


def test_peak_of_cloud_matches_estimate_within_a_voxel(clean_case):
    rec, gt = clean_case
    r = localize(rec)
    peak = np.array(r.cloud["peak_m"])
    est = np.array(r.estimate_m)
    vox = np.array(r.cloud["voxel_m"])
    assert np.all(np.abs(peak - est) <= vox)
    assert abs(sum(r.cloud["weights"]) - 1.0) < 1e-9
    assert r.cloud["mass_covered"] > 0.9


def test_noise_only_is_not_detected():
    for nt in ("white", "flood", "generator"):
        for seed in range(6):
            rec, _ = generate(SynthConfig(noise_only=True, noise_type=nt, seed=seed))
            r = localize(rec)
            assert r.status in ("NO_DETECTION", "INSUFFICIENT_DATA"), (nt, seed, r.status, r.estimate_m)
            assert r.estimate_m is None


def test_status_model_has_reasons_and_no_estimate_on_failure():
    rec, _ = generate(SynthConfig(noise_only=True, seed=0))
    r = localize(rec)
    assert r.reasons and r.estimate_m is None and r.covariance_m2 is None


def test_sensor_drop_changes_uncertainty_not_silently():
    rec, gt = generate(SynthConfig(snr_db=0.0, seed=4))
    full = localize(rec, ground_truth=gt["source_m"])
    keep = [0, 1, 2, 3, 4]
    sub = Recording(rec.fs_hz, [rec.sensors[k] for k in keep], rec.data[keep])
    part = localize(sub, ground_truth=gt["source_m"])
    assert full.status == part.status == "DETECTED"
    assert np.trace(np.array(part.covariance_m2)) > np.trace(np.array(full.covariance_m2))


def test_flatline_channel_is_excluded_and_reported():
    rec, gt = generate(SynthConfig(snr_db=10.0, seed=5))
    d = rec.data.copy()
    d[3] = 0.0
    r = localize(Recording(rec.fs_hz, rec.sensors, d), ground_truth=gt["source_m"])
    assert r.status == "DETECTED"
    assert any("excluded by QC" in w for w in r.warnings)
    assert "FLATLINE" in r.qc[3]["flags"]


def test_too_few_usable_channels_is_insufficient_data():
    rec, _ = generate(SynthConfig(snr_db=10.0, seed=5))
    d = rec.data.copy()
    d[:5] = 0.0
    r = localize(Recording(rec.fs_hz, rec.sensors, d))
    assert r.status == "INSUFFICIENT_DATA"


def test_invalid_input_becomes_invalid_status_with_code():
    rec, _ = generate(SynthConfig(seed=1, duration_s=0.5))
    d = rec.data.copy()
    d[0, 0] = np.nan
    r = localize(Recording(rec.fs_hz, rec.sensors, d))
    assert r.status == "INVALID_INPUT" and r.reasons[0].startswith("NON_FINITE_DATA")


def test_coplanar_array_warns_and_stays_below_surface():
    sensors = [Sensor(s.id, (s.position_m[0], s.position_m[1], 0.0)) for s in default_sensors()]
    rec, gt = generate(SynthConfig(sensors=sensors, snr_db=20.0, seed=2))
    r = localize(rec, ground_truth=gt["source_m"])
    assert any("COPLANAR_ARRAY" in w for w in r.warnings)
    if r.status == "DETECTED":
        assert r.estimate_m[2] < 0  # never reports the mirror image above the surface


def test_collinear_array_warns():
    sensors = [Sensor(f"S{i}", (float(i * 3), 0.0, 0.0)) for i in range(6)]
    rec, _ = generate(SynthConfig(sensors=sensors, snr_db=20.0, seed=2))
    r = localize(rec)
    assert any("COLLINEAR_ARRAY" in w for w in r.warnings)


def test_injected_wrong_delay_pair_is_rejected():
    import itertools

    pos = np.array([s.position_m for s in default_sensors()])
    src = np.array([2.0, 1.0, -6.0])
    v = 3000.0
    d = np.linalg.norm(pos - src, axis=1)
    tau = {(i, j): (d[i] - d[j]) / v for i, j in itertools.combinations(range(8), 2)}
    sig = {p: 5e-5 for p in tau}
    bad = (2, 5)
    tau[bad] += 0.004  # 4 ms error: far outside tolerance
    kept, why = reject_inconsistent(8, tau, sig, set(tau), k_sigma=4.0, floor_s=5e-4)
    assert bad not in kept and bad in why
    assert len(kept) == len(tau) - 1  # nothing else is wrongly rejected


def test_results_carry_provenance():
    rec, _ = generate(SynthConfig(seed=9, snr_db=20.0))
    r = localize(rec)
    assert len(r.input_hash) == 64 and r.versions["software"] and r.config["band_hz"]
    r2 = localize(rec)
    assert r.estimate_m == r2.estimate_m  # deterministic
