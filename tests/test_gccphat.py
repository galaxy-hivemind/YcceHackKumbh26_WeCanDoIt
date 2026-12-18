"""GCC-PHAT against analytically known delays."""

import numpy as np
import pytest

from subsurface.localization.gccphat import gcc_phat

FS = 4000.0
BAND = (40.0, 800.0)


def _pair(delay_s: float, snr_db: float, seed: int, n: int = 16000):
    """Two channels of the same band-limited random source; x_i arrives `delay_s` after x_j.

    ``snr_db`` is the BROADBAND signal/noise power ratio of the independent white noise added to each
    channel (None-noise when snr_db is None). Only relative behaviour is asserted from it."""
    rng = np.random.default_rng(seed)
    n_tot = n + 400
    s = rng.standard_normal(n_tot // 2 + 1) + 1j * rng.standard_normal(n_tot // 2 + 1)
    f = np.fft.rfftfreq(n_tot, 1 / FS)
    s[(f < 60) | (f > 600)] = 0
    xi = np.fft.irfft(s * np.exp(-2j * np.pi * f * delay_s), n_tot)[200 : 200 + n]
    xj = np.fft.irfft(s, n_tot)[200 : 200 + n]
    if snr_db is not None:
        sigma = np.sqrt(np.mean(xj**2) / 10 ** (snr_db / 10.0))
        xi = xi + rng.standard_normal(n) * sigma
        xj = xj + rng.standard_normal(n) * sigma
    return xi, xj


@pytest.mark.parametrize("delay", [0.0, 0.00125, -0.0034, 0.00371234, -0.0081])
def test_recovers_known_delay_noise_free(delay):
    xi, xj = _pair(delay, None, seed=5)
    g = gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01)
    assert abs(g.tau_s - delay) < 0.1 / FS  # within 0.1 sample


def test_sign_convention_tau_ij_is_ti_minus_tj():
    xi, xj = _pair(0.004, None, seed=6)
    assert gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01).tau_s > 0
    assert gcc_phat(xj, xi, FS, band_hz=BAND, max_tau_s=0.01).tau_s < 0


def test_error_decreases_with_snr_and_psr_separates_signal_from_noise():
    delay = 0.00271
    errs = {}
    for snr in (20.0, 0.0):
        e = []
        for seed in range(12):
            xi, xj = _pair(delay, snr, seed)
            e.append(abs(gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01).tau_s - delay))
        errs[snr] = float(np.median(e))
    assert errs[20.0] < 0.25 / FS
    assert errs[20.0] <= errs[0.0] + 1e-9
    rng = np.random.default_rng(0)
    psr_noise = [
        gcc_phat(rng.standard_normal(16000), rng.standard_normal(16000), FS, band_hz=BAND, max_tau_s=0.01).psr
        for _ in range(10)
    ]
    xi, xj = _pair(delay, 0.0, 3)
    psr_sig = gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01).psr
    assert psr_sig > 2 * max(psr_noise)


def test_shape_mismatch_rejected():
    from subsurface.errors import InputValidationError

    with pytest.raises(InputValidationError):
        gcc_phat(np.zeros(100), np.zeros(99), FS, band_hz=BAND, max_tau_s=0.01)
