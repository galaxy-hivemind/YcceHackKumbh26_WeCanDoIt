"""ITERATION_002 analysis: narrow-band line suppression -> localization -> beam -> knock-vs-clutter verdict.

The existing ITERATION_001 localizer is reused unchanged (``localize``). It answers "is there a coherent point
source and where". It cannot tell a knock from a coherent generator or other clutter. The trained detector
classifies the beam steered at that source.

Verdicts: CANDIDATE (a knock-like coherent source; for human verification, not a certified finding),
NO_CANDIDATE (no coherent source, or a coherent source that is not knock-like), INSUFFICIENT_DATA, INVALID_INPUT.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from fractions import Fraction

import numpy as np
from scipy import signal as sps
from scipy.ndimage import median_filter
from scipy.signal import resample_poly

from .. import errors as E
from ..localization.pipeline import LocalizeConfig, localize
from ..localization.synth import default_sensors
from ..localization.types import LocalizationResult, Recording, Sensor, validate_recording
from ..signal.filters import bandpass_zero_phase
from .detector import Detector
from .features import FEATURE_NAMES_V2 as FEATURE_NAMES
from .features import FRAME, HOP, character_features, comb_score, frame_energy

LINE_RATIO = 8.0  # narrow spectral line = PSD above this multiple of the local median
LINE_HALF_WIDTH_HZ = 1.5
# Domain the detector was trained and evaluated in (SEC-018). Outside it the knock score has no validated meaning.
TRAIN_FS = 4000.0
TRAIN_BAND = (40.0, 800.0)
TRAIN_DURATION_S = (2.0, 10.0)
MODES = ("strict", "sensitive", "recall")
MIN_DURATION_S = 1.0
CAVEAT = " Absence of a candidate is not evidence that nobody is there."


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
    domain_issue: str | None = None  # decisive: no verdict is given
    domain_notes: list[str] = field(default_factory=list)  # non-decisive warnings
    degenerate: bool = False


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


def _check_ground_truth(gt) -> None:
    ok = False
    try:
        a = np.asarray(gt, float)
        ok = a.shape == (3,) and bool(np.all(np.isfinite(a)))
    except (TypeError, ValueError):
        pass
    if not ok:
        raise E.InputValidationError("ground_truth must be three finite numbers (x, y, z)", code=E.BAD_PARAMETER)


def extract(rec: Recording, cfg: LocalizeConfig | None = None, ground_truth: list[float] | None = None) -> Extraction:
    cfg = cfg or LocalizeConfig()
    if ground_truth is not None:
        _check_ground_truth(ground_truth)
    try:
        validate_recording(rec)
    except E.SubSurfaceError as exc:
        return Extraction(localize(rec, cfg), error=f"{exc.code}: {exc.message}")
    issue, notes = None, []
    if tuple(float(v) for v in cfg.band_hz) != TRAIN_BAND:
        issue = f"analysis band {cfg.band_hz[0]:g}-{cfg.band_hz[1]:g} Hz differs from the trained band 40-800 Hz"
    fs = float(rec.fs_hz)
    data = rec.data
    if abs(fs - TRAIN_FS) > 1e-6:
        if fs < 2000.0:
            issue = issue or f"sample rate {fs:g} Hz is below the 2 kHz needed for the 40-800 Hz band"
        else:
            fr = Fraction(TRAIN_FS / fs).limit_denominator(1000)
            fs_eff = fs * fr.numerator / fr.denominator
            if abs(fs_eff - TRAIN_FS) > 0.01 * TRAIN_FS:
                issue = issue or f"sample rate {fs:g} Hz cannot be resampled to 4 kHz accurately"
            else:
                data = resample_poly(rec.data, fr.numerator, fr.denominator, axis=1)
                notes.append(f"resampled from {fs:g} Hz to {fs_eff:g} Hz before analysis")
                fs = fs_eff
    dur = data.shape[1] / fs
    if dur < MIN_DURATION_S:
        issue = issue or f"recording is only {dur:.2f} s long; at least {MIN_DURATION_S:g} s is needed"
    if not TRAIN_DURATION_S[0] <= dur <= TRAIN_DURATION_S[1]:
        notes.append(f"recording length {dur:.1f} s is outside the 2-10 s range the detector was evaluated on")
    v0 = float(cfg.tdoa.v_prior[0])
    if not 2500.0 <= v0 <= 3500.0:
        notes.append(f"assumed wave speed {v0:g} m/s is outside the 2500-3500 m/s the detector was evaluated with")
    default_pos = np.array([sn.position_m for sn in default_sensors()])
    pos_now = rec.positions()
    if pos_now.shape != default_pos.shape or not np.allclose(pos_now, default_pos):
        notes.append("sensor layout differs from the 8-sensor array used for training and evaluation")
    data, lines = suppress_lines(data, fs)
    rec2 = Recording(fs, rec.sensors, data, rec.units, rec.meta)
    res = localize(rec2, cfg, ground_truth=ground_truth)
    ex = Extraction(res, lines_hz=lines, domain_issue=issue, domain_notes=notes)
    if res.status != "DETECTED" or res.estimate_m is None:
        return ex
    usable = [q["channel"] for q in res.qc if q["usable"]]
    pos = rec2.positions()[usable]
    xb = bandpass_zero_phase(data[usable], fs, *cfg.band_hz)
    est = np.array(res.estimate_m)
    v = float(res.velocity_m_s or cfg.tdoa.v_prior[0])
    beam = beamform(xb, pos, est, v, fs)
    if not np.all(np.isfinite(beam)) or float(np.max(np.abs(beam))) < 1e-100:
        ex.degenerate = True  # amplitude so small that the features are meaningless (SEC-022)
        return ex
    p_beam = float(np.mean(beam**2))
    p_ch = float(np.mean(xb**2))
    coh = min(1.0, p_beam / max(p_ch, 1e-300))
    used = [d for d in res.pair_delays if d.used]
    psr_med = float(np.median([d.psr for d in used])) if used else 1.0
    frac = len(used) / max(len(res.pair_delays), 1)
    ex.beam = beam
    ex.features = character_features(beam, fs, cfg.band_hz)
    ex.extras = {"coherence_fraction": coh, "median_psr": psr_med, "frac_pairs_used": frac}
    f, psd = sps.welch(beam, fs, nperseg=min(4096, len(beam)), noverlap=min(4096, len(beam)) // 2)
    ex.comb = comb_score(psd, f, cfg.band_hz)[0]
    e = frame_energy(beam - beam.mean())
    t = (np.arange(len(e)) * HOP + FRAME / 2) / fs
    med = float(np.median(e)) + 1e-300
    pk, _ = sps.find_peaks(e, height=3.0 * med, distance=max(1, int(0.15 * fs / HOP)))
    ex.events = [{"t_s": float(t[i]), "strength": float(e[i] / med)} for i in pk[np.argsort(-e[pk])][:10]]
    step = max(1, len(e) // 400)
    ex.timeline = {"t_s": t[::step].tolist(), "energy": (e[::step] / (e.max() + 1e-300)).tolist()}
    return ex


def _json_safe(o):
    """Replace NaN/inf (not valid JSON) by None, recursively; convert numpy scalars/arrays (SEC-022, SEC-031)."""
    if isinstance(o, np.ndarray):
        return _json_safe(o.tolist())
    if isinstance(o, np.generic):
        return _json_safe(o.item())
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    return o


def decide(ex: Extraction, det: Detector | None, mode: str = "strict") -> dict:
    if mode not in MODES:
        raise E.InputValidationError(f"mode must be one of {', '.join(MODES)}", code=E.BAD_PARAMETER)
    return _json_safe(_decide(ex, det, mode))


def _decide(ex: Extraction, det: Detector | None, mode: str) -> dict:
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
    tests.append(
        {
            "name": "inside_training_domain",
            "decisive": ex.domain_issue is not None,
            "passed": ex.domain_issue is None and not ex.domain_notes,
            "detail": ex.domain_issue
            or ("; ".join(ex.domain_notes) or "4 kHz, 40-800 Hz band, 2-10 s, training array"),
        }
    )
    if ex.domain_issue:
        out.update(
            verdict="INSUFFICIENT_DATA",
            headline=f"Outside the detector's validated domain ({ex.domain_issue}): no verdict is given.",
        )
        return out
    if ex.degenerate:
        out.update(verdict="INSUFFICIENT_DATA", headline="Signal amplitude too small or degenerate to classify.")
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
        out.update(verdict="NO_CANDIDATE", headline="No coherent impulsive source across the sensors." + CAVEAT)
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
    out["domain_notes"] = list(ex.domain_notes)
    if knocklike:
        out.update(
            verdict="CANDIDATE", headline="Knock-like coherent source found: candidate for rescuer verification."
        )
    else:
        out.update(
            verdict="NO_CANDIDATE",
            headline="A coherent source exists but it is not knock-like (stationary/periodic clutter or generator)."
            + CAVEAT,
        )
    if ex.domain_notes:  # SEC-027: a verdict outside the evaluated conditions says so in the headline itself
        out["headline"] += " Caution: outside the evaluated conditions (" + "; ".join(ex.domain_notes) + ")."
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
