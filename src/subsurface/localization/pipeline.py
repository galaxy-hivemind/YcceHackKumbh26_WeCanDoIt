"""End-to-end localization pipeline: QC -> bandpass -> GCC-PHAT -> consistency -> TDOA -> result.

Statuses (never a silent number):
  DETECTED           coherent source found, solve converged, residual acceptable
  NO_DETECTION       valid input but no coherent source (too few pairs pass the PSR gate) or inconsistent delays
  INSUFFICIENT_DATA  fewer than 4 usable channels / connected sensors
  INVALID_INPUT      input failed validation (reason carries the stable error code)
"""

from __future__ import annotations

import itertools
import platform
import time
from dataclasses import asdict, dataclass, field

import numpy as np
import scipy

from .. import errors as E
from ..signal.filters import bandpass_zero_phase, check_band
from ..signal.qc import channel_qc, geometry_quality
from .consistency import reject_inconsistent
from .gccphat import gcc_phat
from .tdoa import TdoaConfig, check_grid_budget, credible_ellipsoid, solve_tdoa
from .types import LocalizationResult, PairDelay, Recording, validate_recording

SOFTWARE_VERSION = "0.1.0-iter001"


@dataclass
class LocalizeConfig:
    band_hz: tuple[float, float] = (40.0, 800.0)
    psr_min: float = 6.0  # calibrated on noise-only development data (see ENGINEERING_VALIDATION.md)
    min_pairs: int = 6
    chi2_per_dof_max: float = 6.0
    closure_k_sigma: float = 4.0
    upsample: int = 8
    credible_level: float = 0.90
    tdoa: TdoaConfig = field(default_factory=TdoaConfig)

    def to_dict(self) -> dict:
        return asdict(self)


def _components(n: int, pairs: set[tuple[int, int]]) -> list[set[int]]:
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i, j in pairs:
        parent[find(i)] = find(j)
    groups: dict[int, set[int]] = {}
    for p in {i for pr in pairs for i in pr}:
        groups.setdefault(find(p), set()).add(p)
    return list(groups.values())


def localize(
    rec: Recording, cfg: LocalizeConfig | None = None, ground_truth: list[float] | None = None
) -> LocalizationResult:
    cfg = cfg or LocalizeConfig()
    t0 = time.perf_counter()
    versions = {
        "software": SOFTWARE_VERSION,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "python": platform.python_version(),
    }
    res = LocalizationResult(
        status="INVALID_INPUT", reasons=[], versions=versions, config=cfg.to_dict(), ground_truth_m=ground_truth
    )
    try:
        validate_recording(rec)
        check_band(rec.fs_hz, *cfg.band_hz)
    except E.SubSurfaceError as exc:
        res.reasons = [f"{exc.code}: {exc.message}"]
        res.runtime_s = time.perf_counter() - t0
        return res
    res.input_hash = rec.content_hash()

    pos_all = rec.positions()
    geo = geometry_quality(pos_all)
    res.warnings.extend(geo["warnings"])
    res.qc = channel_qc(rec.data, rec.fs_hz, cfg.band_hz)
    usable_idx = [q["channel"] for q in res.qc if q["usable"]]
    if len(usable_idx) < 4:
        res.status = "INSUFFICIENT_DATA"
        res.reasons = [f"only {len(usable_idx)} usable channels after QC; 4 are required"]
        res.runtime_s = time.perf_counter() - t0
        return res
    if len(usable_idx) < rec.n_channels:
        res.warnings.append(f"{rec.n_channels - len(usable_idx)} channel(s) excluded by QC")

    pos = pos_all[usable_idx]
    n = len(usable_idx)
    x = bandpass_zero_phase(rec.data[usable_idx], rec.fs_hz, *cfg.band_hz)
    v0, sv = cfg.tdoa.v_prior
    v_min = max(v0 - 3 * sv, 0.2 * v0)

    try:
        check_grid_budget(pos, n * (n - 1) // 2, cfg.tdoa)  # fail fast, before the expensive pairwise loop
    except E.SubSurfaceError as exc:
        res.status = "INVALID_INPUT"
        res.reasons = [f"{exc.code}: {exc.message}"]
        res.runtime_s = time.perf_counter() - t0
        return res
    tau: dict[tuple[int, int], float] = {}
    sig: dict[tuple[int, int], float] = {}
    psr: dict[tuple[int, int], float] = {}
    for i, j in itertools.combinations(range(n), 2):
        max_tau = float(np.linalg.norm(pos[i] - pos[j]) / v_min) * 1.05
        g = gcc_phat(x[i], x[j], rec.fs_hz, band_hz=cfg.band_hz, max_tau_s=max_tau, upsample=cfg.upsample)
        tau[(i, j)], sig[(i, j)], psr[(i, j)] = g.tau_s, g.sigma_s, g.psr

    usable_pairs = {p for p, v in psr.items() if v >= cfg.psr_min}
    used_pairs: set[tuple[int, int]] = set()
    reasons: dict[tuple[int, int], str] = {
        p: f"PSR {psr[p]:.1f} below {cfg.psr_min}" for p in tau if p not in usable_pairs
    }
    if len(usable_pairs) < cfg.min_pairs:
        res.status = "NO_DETECTION"
        res.reasons = [
            f"only {len(usable_pairs)} of {len(tau)} channel pairs show a coherent peak "
            f"(PSR >= {cfg.psr_min}); at least {cfg.min_pairs} required"
        ]
    else:
        tol_floor = 2.0 / (rec.fs_hz * cfg.upsample)
        kept, rej = reject_inconsistent(n, tau, sig, usable_pairs, k_sigma=cfg.closure_k_sigma, floor_s=tol_floor)
        reasons.update(rej)
        comps = _components(n, kept)
        main = max(comps, key=len) if comps else set()
        kept = {p for p in kept if p[0] in main and p[1] in main}
        for p in usable_pairs - kept:
            reasons.setdefault(p, "not connected to the main sensor group")
        if len(main) < 4 or len(kept) < cfg.min_pairs:
            res.status = "INSUFFICIENT_DATA"
            res.reasons = [f"after consistency checks only {len(main)} connected sensors / {len(kept)} pairs remain"]
        else:
            ordered = sorted(kept)
            sol = solve_tdoa(
                pos, ordered, np.array([tau[p] for p in ordered]), np.array([sig[p] for p in ordered]), cfg.tdoa
            )
            est = sol.position
            chi_dof = sol.chi2 / sol.dof
            res.velocity_m_s = sol.velocity
            res.normalized_residual = float(chi_dof)
            problems = []
            if not sol.converged:
                problems.append("solver did not converge")
            if chi_dof > cfg.chi2_per_dof_max:
                problems.append(f"delays inconsistent with a single point source (chi2/dof={chi_dof:.1f})")
            if sol.cond > 1e12:
                problems.append("ill-conditioned geometry")
            if problems:
                res.status = "NO_DETECTION"
                res.reasons = problems
            else:
                res.status = "DETECTED"
                res.estimate_m = [float(v) for v in est]
                res.covariance_m2 = sol.covariance.tolist()
                res.credible_region = credible_ellipsoid(sol.covariance, cfg.credible_level)
                res.cloud = sol.cloud
                frac = len(kept) / max(len(tau), 1)
                # UNCALIBRATED heuristic in [0,1]; not a probability (see PRD FR-LOC-010).
                res.detection_confidence = float(np.clip(frac * (1 - chi_dof / cfg.chi2_per_dof_max), 0, 1))
                if sol.cond > 1e8:
                    res.warnings.append("poorly conditioned geometry: uncertainty is large in some direction")
                if not (2.0 <= -est[2] <= 8.0):
                    res.warnings.append("estimated depth outside the validated 2-8 m range")
            used_pairs = set(kept)

    res.pair_delays = [
        PairDelay(
            i=usable_idx[p[0]],
            j=usable_idx[p[1]],
            tau_s=tau[p],
            psr=psr[p],
            sigma_s=sig[p],
            used=p in used_pairs,
            reason=reasons.get(p, ""),
        )
        for p in sorted(tau)
    ]
    if res.estimate_m is not None and ground_truth is not None:
        res.error_m = float(np.linalg.norm(np.array(res.estimate_m) - np.array(ground_truth)))
    res.runtime_s = time.perf_counter() - t0
    return res
