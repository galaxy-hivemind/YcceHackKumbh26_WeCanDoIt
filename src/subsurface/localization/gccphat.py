"""GCC-PHAT pairwise delay estimation (FR-LOC-006).

Convention: ``tau_ij = t_i - t_j`` (arrival time at sensor i minus at sensor j).
For X_i(f) = S(f) e^{-j2 pi f t_i}:  X_i X_j* = |S|^2 e^{-j2 pi f (t_i - t_j)}, so the inverse FFT of the
PHAT-whitened cross spectrum peaks at +tau_ij.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import windows as sps_windows

from .. import errors as E


@dataclass
class GccResult:
    tau_s: float
    psr: float
    sigma_s: float
    peak: float


def gcc_phat(
    x_i: np.ndarray,
    x_j: np.ndarray,
    fs: float,
    *,
    band_hz: tuple[float, float],
    max_tau_s: float,
    upsample: int = 8,
    exclusion_s: float | None = None,
) -> GccResult:
    """Delay of x_i relative to x_j, with sub-sample refinement and a quality metric.

    PHAT whitening (unit-magnitude cross spectrum) sharpens the peak and resists reverberation, but
    amplifies bins where there is only noise, so the spectrum is restricted to ``band_hz``.

    PSR (peak-to-sidelobe ratio) = peak / RMS of the correlation outside +/-exclusion window. In
    noise-only data PSR stays near the extreme-value level of the correlation; a real coherent source
    produces a much larger PSR.

    ``sigma_s`` is a HEURISTIC: FWHM/2.355 / sqrt(max(PSR-1, 1)), floored by the sampling grid.
    It is not a Cramer-Rao bound; its calibration is measured by the credible-region coverage test.
    """
    if x_i.shape != x_j.shape or x_i.ndim != 1:
        raise E.InputValidationError("channels must be 1-D and of equal length", code=E.SHAPE_MISMATCH)
    n = x_i.shape[0]
    nfft = 1 << int(np.ceil(np.log2(2 * n)))
    # Tukey (alpha=0.1) taper: a rectangular window leaks energy into bins outside the source band and PHAT would
    # give those bins full weight. The taper does not change delays (same window on both channels).
    win = sps_windows.tukey(n, 0.1)
    xi = (x_i - x_i.mean()) * win
    xj = (x_j - x_j.mean()) * win
    Xi = np.fft.rfft(xi, nfft)
    Xj = np.fft.rfft(xj, nfft)
    G = Xi * np.conj(Xj)
    mag = np.abs(G)
    f = np.fft.rfftfreq(nfft, 1.0 / fs)
    mask = (f >= band_hz[0]) & (f <= band_hz[1])
    Gp = np.zeros_like(G)
    # Numerical guard: PHAT gives unit weight to every bin, including bins that hold nothing but
    # round-off. Drop bins >160 dB below the strongest cross-spectrum bin (never active on real data).
    good = mask & (mag > 1e-8 * (mag.max() + 1e-300))
    Gp[good] = G[good] / mag[good]
    nup = nfft * upsample
    cc = np.fft.irfft(Gp, nup)  # zero-pads high frequencies => band-limited interpolation
    fs_up = fs * upsample
    # lag index k -> tau = k / fs_up (circular; negative lags are at the end)
    max_lag = int(np.floor(max_tau_s * fs_up))
    max_lag = min(max_lag, nup // 2 - 2)
    lags = np.concatenate([np.arange(0, max_lag + 1), np.arange(-max_lag, 0)])
    vals = cc[lags]
    k_peak = int(np.argmax(vals))
    peak = float(vals[k_peak])
    lag0 = int(lags[k_peak])
    # parabolic refinement on the (already 8x interpolated) grid
    y0, y1, y2 = cc[(lag0 - 1) % nup], cc[lag0 % nup], cc[(lag0 + 1) % nup]
    denom = y0 - 2 * y1 + y2
    frac = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-30 else 0.0
    frac = float(np.clip(frac, -1, 1))
    tau = (lag0 + frac) / fs_up

    excl = exclusion_s if exclusion_s is not None else 4.0 / (band_hz[1] - band_hz[0])
    excl_lags = int(excl * fs_up)
    all_lags = np.arange(-nup // 2, nup // 2)
    far = np.abs(all_lags - lag0) > excl_lags
    far &= np.abs(all_lags) <= max_lag + excl_lags
    off = cc[all_lags[far] % nup]
    rms = float(np.sqrt(np.mean(off**2))) if off.size > 10 else float(np.sqrt(np.mean(cc**2)))
    psr = peak / rms if rms > 0 else 0.0

    half = peak / 2.0
    left = lag0
    while left > lag0 - 40 * upsample and cc[left % nup] > half:
        left -= 1
    right = lag0
    while right < lag0 + 40 * upsample and cc[right % nup] > half:
        right += 1
    fwhm = max((right - left) / fs_up, 1.0 / fs_up)
    floor = 1.0 / (fs_up * np.sqrt(12.0))
    sigma = max(fwhm / 2.355 / np.sqrt(max(psr - 1.0, 1.0)), floor)
    return GccResult(tau_s=float(tau), psr=float(psr), sigma_s=float(sigma), peak=peak)
