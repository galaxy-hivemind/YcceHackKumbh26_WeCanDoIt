"""Generator must be exact and deterministic: it is the ground-truth oracle for every other test."""

import numpy as np

from subsurface.localization.synth import SynthConfig, generate
from subsurface.localization.types import validate_recording
from subsurface.signal.filters import band_power


def test_travel_times_match_geometry():
    cfg = SynthConfig(source_m=(1.0, 2.0, -4.0), velocity_m_s=2500.0, seed=3)
    rec, truth = generate(cfg)
    pos = rec.positions()
    expect = np.linalg.norm(pos - np.array(cfg.source_m), axis=1) / 2500.0
    assert np.allclose(truth["arrival_times_s"], expect, atol=1e-12)


def test_deterministic_for_seed():
    a, _ = generate(SynthConfig(seed=7))
    b, _ = generate(SynthConfig(seed=7))
    c, _ = generate(SynthConfig(seed=8))
    assert np.array_equal(a.data, b.data)
    assert not np.array_equal(a.data, c.data)


def test_snr_definition_is_met_per_channel():
    # Reconstruct the clean part by generating at very high SNR and compare band powers.
    for snr in (-10.0, -5.0, 10.0):
        cfg = SynthConfig(snr_db=snr, seed=11, noise_type="white")
        rec, _ = generate(cfg)
        clean, _ = generate(SynthConfig(snr_db=200.0, seed=11, noise_type="white"))
        noise = rec.data - clean.data
        p_s = band_power(clean.data, cfg.fs_hz, *cfg.band_hz)
        p_n = band_power(noise, cfg.fs_hz, *cfg.band_hz)
        measured = 10 * np.log10(p_s / p_n)
        assert np.allclose(measured, snr, atol=0.05)


def test_generated_recording_is_valid_for_all_noise_types():
    for nt in ("white", "flood", "generator"):
        rec, _ = generate(SynthConfig(noise_type=nt, seed=2))
        validate_recording(rec)
        assert np.all(np.isfinite(rec.data))
