"""Knock-vs-clutter features computed on a delay-and-sum beam steered at the localized source.

Why a beam: at -5..-10 dB per-channel SNR a knock is not visible in one channel. Aligning the channels on the
estimated source and averaging adds coherent gain (about 9 dB for 8 sensors), so the temporal character of the
*source* (impulsive and intermittent vs stationary or periodic) becomes measurable.
"""

from __future__ import annotations

import numpy as np
from scipy import signal as sps
from scipy.ndimage import maximum_filter1d

FRAME = 200  # 50 ms at 4 kHz
HOP = 100
FEATURE_NAMES = [
    "log_kurtosis",
    "log_crest",
    "log_frame_cv",
    "top_decile_energy",
    "event_density",
    "log_burstiness",
    "log_flatness",
    "log_comb",
    "periodicity",
]


def frame_energy(x: np.ndarray, frame: int = FRAME, hop: int = HOP) -> np.ndarray:
    n = (len(x) - frame) // hop + 1
    if n < 4:
        return np.array([float(np.mean(x**2))] * 4)
    idx = np.arange(frame)[None, :] + hop * np.arange(n)[:, None]
    return np.mean(x[idx] ** 2, axis=1)


def comb_score(psd: np.ndarray, f: np.ndarray, band: tuple[float, float]) -> tuple[float, float]:
    """Strength of a harmonic comb: best mean (line / median) over fundamentals 20-150 Hz. Returns (score, f0)."""
    m = (f >= band[0]) & (f <= band[1])
    if m.sum() < 8:
        return 1.0, 0.0
    med = float(np.median(psd[m])) + 1e-300
    peak = maximum_filter1d(psd, 3)
    best, f0b = 0.0, 0.0
    for f0 in np.arange(20.0, 150.0, 0.25):
        ks = np.arange(1, int(band[1] // f0) + 1)
        ks = ks[ks * f0 >= band[0]]
        if len(ks) < 2:
            continue
        s = float(np.mean(np.interp(ks * f0, f, peak) / med))
        if s > best:
            best, f0b = s, float(f0)
    return best, f0b


def beam_features(b: np.ndarray, fs: float, band: tuple[float, float]) -> np.ndarray:
    """Character-only features (no strength features such as PSR or coherence: those encode SNR, not source type)."""
    b = np.asarray(b, float)
    amp = float(np.max(np.abs(b)))
    x = (b / amp if amp > 0 else b) - float(np.mean(b / amp if amp > 0 else b))  # scale-invariant (no underflow)
    rms = float(np.sqrt(np.mean(x**2))) + 1e-300
    kurt = float(np.mean(x**4)) / rms**4
    crest = float(np.max(np.abs(x))) / rms
    e = frame_energy(x)
    med = float(np.median(e)) + 1e-300
    cv = float(np.std(e) / (np.mean(e) + 1e-300))
    top = float(np.sort(e)[::-1][: max(1, len(e) // 10)].sum() / (e.sum() + 1e-300))
    dens = float(np.mean(e > 3.0 * med))
    burst = float(np.mean(e)) / med
    f, psd = sps.welch(x, fs, nperseg=min(4096, len(x)), noverlap=min(4096, len(x)) // 2)
    m = (f >= band[0]) & (f <= band[1])
    p = psd[m] + 1e-300
    flat = float(np.exp(np.mean(np.log(p))) / np.mean(p))
    comb, _ = comb_score(psd, f, band)
    ed = e - e.mean()
    ac = np.correlate(ed, ed, "full")[len(ed) - 1 :]
    ac = ac / (ac[0] + 1e-300)
    per = float(np.max(ac[3 : min(60, len(ac))])) if len(ac) > 6 else 0.0
    return np.array(
        [
            np.log(max(kurt, 1e-3)),
            np.log(max(crest, 1e-3)),
            np.log(max(cv, 1e-3)),
            top,
            dens,
            np.log(max(burst, 1e-3)),
            np.log(max(flat, 1e-6)),
            np.log(max(comb, 1e-3)),
            per,
        ]
    )


FEATURE_NAMES_V2 = FEATURE_NAMES + [
    "log_event_rate",
    "interval_cv",
    "log_attack_ms",
    "log_decay_ms",
    "low_band_frac",
    "mid_band_frac",
    "log_centroid",
    "log_beam_kurt_fine",
]


def character_features(b: np.ndarray, fs: float, band: tuple[float, float]) -> np.ndarray:
    """Base character features plus event-shape, event-timing and spectral-balance features."""
    base = beam_features(b, fs, band)
    b = np.asarray(b, float)
    amp = float(np.max(np.abs(b)))
    b = b / amp if amp > 0 else b
    x = b - float(np.mean(b))
    fr, hp = 50, 25  # 12.5 ms frames
    e = frame_energy(x, fr, hp)
    med = float(np.median(e)) + 1e-300
    dur = len(x) / fs
    pk, _ = sps.find_peaks(e, height=4.0 * med, distance=8)
    rate = len(pk) / dur
    if len(pk) >= 3:
        iv = np.diff(pk) * hp / fs
        icv = float(np.std(iv) / (np.mean(iv) + 1e-300))
    else:
        icv = 2.0
    att, dec = [], []
    for i in pk[:30]:
        half = 0.5 * e[i]
        a = i
        while a > 0 and e[a] > half and i - a < 40:
            a -= 1
        d = i
        while d < len(e) - 1 and e[d] > half and d - i < 80:
            d += 1
        att.append((i - a) * hp / fs * 1e3)
        dec.append((d - i) * hp / fs * 1e3)
    la = float(np.log(max(np.mean(att), 1.0))) if att else np.log(40.0)
    ld = float(np.log(max(np.mean(dec), 1.0))) if dec else np.log(100.0)
    f, psd = sps.welch(x, fs, nperseg=min(1024, len(x)), noverlap=min(1024, len(x)) // 2)

    def bp(lo, hi):
        m = (f >= lo) & (f < hi)
        return float(psd[m].sum())

    tot = bp(band[0], band[1]) + 1e-300
    low, mid = bp(40, 150) / tot, bp(150, 400) / tot
    m = (f >= band[0]) & (f <= band[1])
    cen = float((f[m] * psd[m]).sum() / (psd[m].sum() + 1e-300))
    fine = frame_energy(x, 20, 10)
    kf = float(np.mean((fine - fine.mean()) ** 4) / (np.var(fine) ** 2 + 1e-300))
    return np.concatenate([base, [np.log1p(rate), icv, la, ld, low, mid, np.log(max(cen, 1.0)), np.log(max(kf, 1e-3))]])
