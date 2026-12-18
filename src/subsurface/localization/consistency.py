"""Delay consistency checks (FR-LOC-007).

For exact delays tau_ij = t_i - t_j, every triplet closes: tau_ij + tau_jk - tau_ik = 0.
A corrupted pair appears in many triplets that all fail to close, so the median closure residual
over the triplets containing a pair is a robust per-pair score.
"""

from __future__ import annotations

import itertools

import numpy as np


def closure_scores(
    n: int, tau: dict[tuple[int, int], float], usable: set[tuple[int, int]]
) -> dict[tuple[int, int], float]:
    """Median |closure residual| per pair over triplets whose three pairs are all usable.

    Pairs with no complete triplet get ``nan`` (cannot be assessed)."""

    def t(i: int, j: int) -> float:
        return tau[(i, j)] if i < j else -tau[(j, i)]

    def ok(i: int, j: int) -> bool:
        return ((i, j) if i < j else (j, i)) in usable

    res: dict[tuple[int, int], list[float]] = {p: [] for p in usable}
    for i, j, k in itertools.combinations(range(n), 3):
        if ok(i, j) and ok(j, k) and ok(i, k):
            r = abs(t(i, j) + t(j, k) - t(i, k))
            for a, b in ((i, j), (j, k), (i, k)):
                res[(a, b)].append(r)
    return {p: (float(np.median(v)) if v else float("nan")) for p, v in res.items()}


def reject_inconsistent(
    n: int,
    tau: dict[tuple[int, int], float],
    sigma: dict[tuple[int, int], float],
    usable: set[tuple[int, int]],
    *,
    k_sigma: float = 4.0,
    floor_s: float = 0.0,
    max_rounds: int = 3,
) -> tuple[set[tuple[int, int]], dict[tuple[int, int], str]]:
    """Iteratively drop the worst pair whose median closure residual exceeds its tolerance."""
    usable = set(usable)
    reasons: dict[tuple[int, int], str] = {}
    for _ in range(min(max_rounds * len(usable), 40)):
        scores = closure_scores(n, tau, usable)
        worst, worst_ratio = None, 1.0
        for p, s in scores.items():
            if np.isnan(s):
                continue
            tol = max(k_sigma * float(np.sqrt(3.0)) * sigma[p], floor_s)
            ratio = s / tol
            if ratio > worst_ratio:
                worst, worst_ratio = p, ratio
        if worst is None:
            break
        usable.discard(worst)
        reasons[worst] = f"closure residual {scores[worst] * 1e3:.3f} ms exceeds tolerance"
    return usable, reasons
