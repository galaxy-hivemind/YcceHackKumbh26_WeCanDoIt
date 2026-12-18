"""Per-channel quality control (FR-LOC-003) and array geometry quality (FR-LOC-002)."""

from __future__ import annotations

import numpy as np

from .filters import band_power


def channel_qc(data: np.ndarray, fs: float, band: tuple[float, float]) -> list[dict]:
    """QC flags per channel.

    ``band_psd_ratio_db`` compares in-band power spectral density with the PSD above the band.
    It is a *proxy* for signal quality, NOT a true SNR: a true SNR needs a noise-only reference
    that a single recording does not provide.
    """
    out = []
    f_lo, f_hi = band
    nyq = fs / 2
    for k in range(data.shape[0]):
        x = data[k]
        peak = float(np.max(np.abs(x)))
        flags: list[str] = []
        if peak == 0 or float(np.std(x)) < 1e-12 * max(peak, 1e-300):
            flags.append("FLATLINE")
        clip_frac = float(np.mean(np.abs(x) >= 0.999 * peak)) if peak > 0 else 0.0
        if clip_frac > 0.01:
            flags.append("CLIPPING_SUSPECTED")
        in_p = float(band_power(x, fs, f_lo, f_hi)[0])
        in_bw = f_hi - f_lo
        hi_lo, hi_hi = min(f_hi * 1.2, nyq * 0.98), nyq * 0.999
        ratio_db = None
        if hi_hi > hi_lo and in_p > 0:
            out_p = float(band_power(x, fs, hi_lo, hi_hi)[0])
            if out_p > 0:
                ratio_db = float(10 * np.log10((in_p / in_bw) / (out_p / (hi_hi - hi_lo))))
        out.append(
            {
                "channel": k,
                "rms": float(np.sqrt(np.mean(x**2))),
                "peak": peak,
                "clipped_fraction": clip_frac,
                "band_psd_ratio_db": ratio_db,
                "flags": flags,
                "usable": "FLATLINE" not in flags,
            }
        )
    return out


def geometry_quality(positions: np.ndarray) -> dict:
    """Detect geometries that make 3-D TDOA ill-posed.

    * coplanar array  -> a source at (x, y, +z) and (x, y, -z) give identical delays (mirror
      ambiguity); the solver resolves it only through the below-surface constraint.
    * collinear array -> rotation about the line is unobservable.
    """
    p = np.asarray(positions, float)
    c = p - p.mean(axis=0)
    s = np.linalg.svd(c, compute_uv=False)
    extent = float(s[0]) if s[0] > 0 else 1.0
    coplanar = bool(s[2] / extent < 1e-3) if len(s) >= 3 else True
    collinear = bool(s[1] / extent < 1e-3)
    z_range = float(p[:, 2].max() - p[:, 2].min())
    warnings = []
    if collinear:
        warnings.append("COLLINEAR_ARRAY: rotation about the sensor line is unobservable")
    elif coplanar:
        warnings.append(
            "COPLANAR_ARRAY: depth sign is ambiguous (mirror image above the plane); "
            "result relies on the below-surface constraint and depth accuracy is degraded"
        )
    return {
        "coplanar": coplanar,
        "collinear": collinear,
        "z_range_m": z_range,
        "singular_values": [float(v) for v in s],
        "warnings": warnings,
    }
