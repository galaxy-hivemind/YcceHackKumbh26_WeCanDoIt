"""ITERATION_002 analysis: narrow-band line suppression -> localization -> beam -> knock-vs-clutter verdict.

The existing ITERATION_001 localizer is reused unchanged (``localize``). It answers "is there a coherent point
source and where". It cannot tell a knock from a coherent generator or other clutter. The trained detector
classifies the beam steered at that source.

Verdicts: CANDIDATE (a knock-like coherent source; for human verification, not a certified finding),
NO_SURVIVOR_SIGNAL (no coherent source, or a coherent source that is not knock-like), INSUFFICIENT_DATA, INVALID_INPUT.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from scipy import signal as sps
from scipy.ndimage import median_filter

from .. import errors as E
from ..localization.pipeline import LocalizeConfig, localize
from ..localization.types import LocalizationResult, Recording, Sensor, validate_recording
from ..signal.filters import bandpass_zero_phase
from .detector import Detector
from .features import FEATURE_NAMES_V2 as FEATURE_NAMES
from .features import FRAME, HOP, character_features, comb_score, frame_energy

LINE_RATIO = 8.0  # narrow spectral line = PSD above this multiple of the local median
LINE_HALF_WIDTH_HZ = 1.5


@dataclass
class Extraction:
    localization: LocalizationResult
    features: np.ndarray | None = None
    lines_hz: list[float] = field(default_factory=list)
    comb: float = 0.0
    timeline: dict | None = None
    events: list[dict] = field(default_factory=list)
    error: str | None = None
    extras: dict = field(default_factory=dict)
    beam: np.ndarray | None = None


def suppress_lines(data: np.ndarray, fs: float) -> tuple[np.ndarray, list[float]]:
    """Remove narrow-band lines (generator/engine harmonics) common to the array, in the frequency domain."""
    nper = min(4096, data.shape[1])
    f, psd = sps.welch(data, fs, nperseg=nper, noverlap=nper // 2, axis=-1)
    p = psd.mean(axis=0)
    med = median_filter(p, size=min(81, (len(p) // 2) * 2 - 1), mode="nearest") + 1e-300
    lines = f[(p > LINE_RATIO * med) & (f > 20.0)]
    if lines.size == 0:
        return data, []
    n = data.shape[1]
    fr = np.fft.rfftfreq(n, 1 / fs)
    keep = np.ones_like(fr)
    for fc in lines:
        keep[np.abs(fr - fc) <= LINE_HALF_WIDTH_HZ] = 0.0
    out = np.fft.irfft(np.fft.rfft(data, axis=-1) * keep, n, axis=-1)
    return out, [float(v) for v in lines]


def beamform(x: np.ndarray, pos: np.ndarray, src: np.ndarray, v: float, fs: float) -> np.ndarray:
    t = np.linalg.norm(pos - src, axis=1) / v
    shift = t - t.min()
    f = np.fft.rfftfreq(x.shape[1], 1 / fs)
    X = np.fft.rfft(x, axis=-1) * np.exp(2j * np.pi * f[None, :] * shift[:, None])
    return np.fft.irfft(X, x.shape[1], axis=-1).mean(axis=0)


def extract(rec: Recording, cfg: LocalizeConfig | None = None, ground_truth: list[float] | None = None) -> Extraction:
    cfg = cfg or LocalizeConfig()
    try:
        validate_recording(rec)
    except E.SubSurfaceError as exc:
        return Extraction(localize(rec, cfg), error=f"{exc.code}: {exc.message}")
    data, lines = suppress_lines(rec.data, rec.fs_hz)
    rec2 = Recording(rec.fs_hz, rec.sensors, data, rec.units, rec.meta)
    res = localize(rec2, cfg, ground_truth=ground_truth)
    ex = Extraction(res, lines_hz=lines)
    if res.status != "DETECTED" or res.estimate_m is None:
        return ex
    usable = [q["channel"] for q in res.qc if q["usable"]]
    pos = rec2.positions()[usable]
    xb = bandpass_zero_phase(data[usable], rec.fs_hz, *cfg.band_hz)
    est = np.array(res.estimate_m)
    v = float(res.velocity_m_s or cfg.tdoa.v_prior[0])
    beam = beamform(xb, pos, est, v, rec.fs_hz)
    p_beam = float(np.mean(beam**2))
    p_ch = float(np.mean(xb**2))
    coh = min(1.0, p_beam / max(p_ch, 1e-300))
    used = [d for d in res.pair_delays if d.used]
    psr_med = float(np.median([d.psr for d in used])) if used else 1.0
    frac = len(used) / max(len(res.pair_delays), 1)
    ex.beam = beam
    ex.features = character_features(beam, rec.fs_hz, cfg.band_hz)
    ex.extras = {"coherence_fraction": coh, "median_psr": psr_med, "frac_pairs_used": frac}
    f, psd = sps.welch(beam, rec.fs_hz, nperseg=min(4096, len(beam)), noverlap=min(4096, len(beam)) // 2)
    ex.comb = comb_score(psd, f, cfg.band_hz)[0]
    e = frame_energy(beam - beam.mean())
    t = (np.arange(len(e)) * HOP + FRAME / 2) / rec.fs_hz
    med = float(np.median(e)) + 1e-300
    pk, _ = sps.find_peaks(e, height=3.0 * med, distance=max(1, int(0.15 * rec.fs_hz / HOP)))
    ex.events = [{"t_s": float(t[i]), "strength": float(e[i] / med)} for i in pk[np.argsort(-e[pk])][:10]]
    step = max(1, len(e) // 400)
    ex.timeline = {"t_s": t[::step].tolist(), "energy": (e[::step] / (e.max() + 1e-300)).tolist()}
    return ex


def decide(ex: Extraction, det: Detector | None, mode: str = "strict") -> dict:
    res = ex.localization
    tests: list[dict] = []
    out: dict = {
        "localization": asdict(res),
        "events": ex.events,
        "timeline": ex.timeline,
        "suppressed_lines_hz": ex.lines_hz[:40],
        "detector": None,
        "tests": tests,
    }
    tests.append(
        {
            "name": "narrowband_lines",
            "decisive": False,
            "passed": True,
            "detail": f"{len(ex.lines_hz)} narrow spectral line(s) suppressed before localization"
            + (
                f" (about {min(ex.lines_hz):.0f}-{max(ex.lines_hz):.0f} Hz: generator/engine-like)"
                if ex.lines_hz
                else ""
            ),
        }
    )
    if ex.error:
        out.update(verdict="INVALID_INPUT", headline=ex.error)
        return out
    if res.status in ("INSUFFICIENT_DATA", "INVALID_INPUT"):
        out.update(verdict=res.status, headline="; ".join(res.reasons))
        return out
    if res.status != "DETECTED" or ex.features is None:
        tests.append(
            {
                "name": "coherent_source",
                "decisive": True,
                "passed": False,
                "detail": "no coherent point source: " + "; ".join(res.reasons),
            }
        )
        out.update(verdict="NO_SURVIVOR_SIGNAL", headline="No coherent impulsive source across the sensors.")
        return out
    tests.append(
        {
            "name": "coherent_source",
            "decisive": True,
            "passed": True,
            "detail": f"delays agree with one point source (chi2/dof {res.normalized_residual:.2f})",
        }
    )
    if det is None:
        out.update(
            verdict="INSUFFICIENT_DATA", headline="knock detector model not loaded (run scripts/train_detector.py)"
        )
        return out
    p = float(det.score(ex.features)[0])
    thr = det.threshold_for(mode, ex.extras.get("coherence_fraction"))
    names = FEATURE_NAMES
    contrib = det.contributions(ex.features)
    top = sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:3]
    out["detector"] = {
        "model": "knock_detector_v1",
        "score": p,
        "threshold": thr,
        "mode": mode,
        "features": dict(zip(names, [float(v) for v in ex.features], strict=True)),
        "top_contributions": [{"feature": k, "value": v} for k, v in top],
        "extras": ex.extras,
        "note": "model output on synthetic + ESC-50 data; not a calibrated probability",
    }
    knocklike = p >= thr
    tests.append(
        {
            "name": "impulsive_intermittent_source",
            "decisive": True,
            "passed": bool(knocklike),
            "detail": f"knock score {p:.2f} vs {mode} threshold {thr:.2f}; strongest cues: "
            + ", ".join(f"{k} ({v:+.1f})" for k, v in top),
        }
    )
    tests.append(
        {
            "name": "harmonic_comb_in_source",
            "decisive": False,
            "passed": bool(ex.comb < 6.0),
            "detail": f"comb strength {ex.comb:.1f} (>= 6 means stationary engine-like harmonics)",
        }
    )
    tests.append(
        {
            "name": "depth_in_validated_range",
            "decisive": False,
            "passed": bool(res.estimate_m and 2.0 <= -res.estimate_m[2] <= 8.0),
            "detail": f"estimated depth {-res.estimate_m[2]:.1f} m (validated 2-8 m)" if res.estimate_m else "",
        }
    )
    if knocklike:
        out.update(
            verdict="CANDIDATE", headline="Knock-like coherent source found: candidate for rescuer verification."
        )
    else:
        out.update(
            verdict="NO_SURVIVOR_SIGNAL",
            headline="A coherent source exists but it is not knock-like (stationary/periodic clutter or generator).",
        )
    return out


def analyze(
    rec: Recording,
    det: Detector | None,
    cfg: LocalizeConfig | None = None,
    ground_truth: list[float] | None = None,
    mode: str = "strict",
) -> dict:
    return decide(extract(rec, cfg, ground_truth), det, mode)


__all__ = ["Extraction", "analyze", "decide", "extract", "suppress_lines", "beamform", "Sensor"]
