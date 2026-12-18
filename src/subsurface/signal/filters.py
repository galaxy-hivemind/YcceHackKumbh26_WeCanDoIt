"""Band-limiting and band-power utilities (SciPy only, no web imports)."""

from __future__ import annotations

import numpy as np
from scipy import signal as sps

from .. import errors as E


def check_band(fs: float, f_lo: float, f_hi: float) -> None:
    if not (0 < f_lo < f_hi < fs / 2):
        raise E.InputValidationError(
            f"band must satisfy 0 < f_lo < f_hi < fs/2 (got {f_lo}-{f_hi} Hz at fs={fs} Hz)",
            code=E.BAD_PARAMETER,
        )


def bandpass_zero_phase(x: np.ndarray, fs: float, f_lo: float, f_hi: float, order: int = 4) -> np.ndarray:
    """Zero-phase Butterworth bandpass (forward-backward), applied along the last axis.

    Zero phase matters: a causal filter would delay every channel by the same amount only if
    the channels were identical, and would distort cross-channel timing otherwise.
    """
    check_band(fs, f_lo, f_hi)
    sos = sps.butter(order, [f_lo, f_hi], btype="bandpass", fs=fs, output="sos")
    return sps.sosfiltfilt(sos, x, axis=-1)


def band_power(x: np.ndarray, fs: float, f_lo: float, f_hi: float) -> np.ndarray:
    """Mean-square power of ``x`` restricted to [f_lo, f_hi] via FFT (Parseval), per row."""
    x = np.atleast_2d(x)
    n = x.shape[-1]
    spec = np.fft.rfft(x - x.mean(axis=-1, keepdims=True), axis=-1)
    f = np.fft.rfftfreq(n, 1.0 / fs)
    m = (f >= f_lo) & (f <= f_hi)
    w = np.full(f.shape, 2.0)
    w[0] = 1.0
    if n % 2 == 0:
        w[-1] = 1.0
    return (w[m] * np.abs(spec[:, m]) ** 2).sum(axis=-1) / (n * n)
