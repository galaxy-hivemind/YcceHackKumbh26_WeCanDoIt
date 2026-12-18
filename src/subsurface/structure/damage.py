"""Damage-degraded friction and the uncertainty model (ITERATION_008).

!!! Every number below is an ENGINEERING ASSUMPTION chosen conservatively by the developers. None comes from a design
code or a test programme, and none has been reviewed by a civil engineer (status: UNREVIEWED). They turn the surface
features on the feature sheet into one multiplier on the contact friction coefficient. They are placeholders to be
replaced after review, kept in this one table with a rationale per row so a reviewer can challenge each.
"""

from __future__ import annotations

import numpy as np

REVIEW_STATUS = "unreviewed"
MU_BASE_RANGE = (0.45, 0.75)  # dry concrete/masonry on concrete/masonry, handbook-style range (assumption)

# (field, predicate-kind, value/threshold, factor, rationale). Factors multiply; all <= 1.
DAMAGE_TABLE: list[dict] = [
    {
        "field": "crack_pattern",
        "when": "diagonal_shear",
        "factor": 0.90,
        "why": "shear cracking suggests lost interface integrity",
    },
    {
        "field": "crack_pattern",
        "when": "map",
        "factor": 0.92,
        "why": "map cracking suggests widespread surface deterioration",
    },
    {
        "field": "crack_pattern",
        "when": "vertical",
        "factor": 0.95,
        "why": "vertical cracks are less tied to shear transfer",
    },
    {"field": "crack_width_mm", "when": ">=5", "factor": 0.90, "why": "wide cracks reduce effective contact"},
    {"field": "crack_width_mm", "when": ">=2", "factor": 0.95, "why": "moderate cracks"},
    {"field": "spalling", "when": "severe", "factor": 0.90, "why": "lost cover and rough surface"},
    {"field": "spalling", "when": "minor", "factor": 0.97, "why": "minor surface loss"},
    {"field": "corrosion", "when": "heavy", "factor": 0.90, "why": "corrosion products weaken interfaces"},
    {"field": "corrosion", "when": "light", "factor": 0.97, "why": "light corrosion"},
    {"field": "wetness", "when": "flooded", "factor": 0.75, "why": "water films reduce friction strongly"},
    {"field": "wetness", "when": "wet", "factor": 0.85, "why": "wet surfaces reduce friction"},
    {"field": "wetness", "when": "damp", "factor": 0.95, "why": "damp surfaces"},
    {"field": "heat_fire", "when": "burned", "factor": 0.80, "why": "fire damage weakens surfaces"},
    {"field": "heat_fire", "when": "heat_exposed", "factor": 0.90, "why": "heat exposure"},
    {
        "field": "connection_state",
        "when": "failed",
        "factor": 0.80,
        "why": "failed connections no longer restrain movement",
    },
    {"field": "connection_state", "when": "damaged", "factor": 0.90, "why": "damaged connections"},
    {
        "field": "exposed_rebar",
        "when": "true",
        "factor": 0.95,
        "why": "exposed bars indicate spalled, damaged concrete",
    },
    {"field": "trend", "when": "growing", "factor": 0.90, "why": "damage is still progressing"},
]
FIELDS = list(dict.fromkeys(r["field"] for r in DAMAGE_TABLE))


def _matches(row: dict, value) -> bool:
    w = row["when"]
    if w.startswith(">="):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= float(w[2:])
    if w == "true":
        return value is True
    return value == w


def field_factor(field: str, value) -> tuple[float, str | None]:
    """The strongest (smallest) matching factor of one field, with its reason; (1.0, None) if none matches."""
    best, why = 1.0, None
    for r in DAMAGE_TABLE:
        if r["field"] == field and _matches(r, value) and r["factor"] < best:
            best, why = r["factor"], r["why"]
    return best, why


def worst_factor(field: str) -> float:
    return min(r["factor"] for r in DAMAGE_TABLE if r["field"] == field)


def describe(fields: dict) -> list[dict]:
    """The rows that apply to this sheet, for display."""
    out = []
    for f in FIELDS:
        rec = fields.get(f)
        if rec is None:
            continue
        fac, why = field_factor(f, rec["value"])
        if why:
            out.append(
                {
                    "field": f,
                    "value": rec["value"],
                    "factor": fac,
                    "why": why,
                    "source": rec["source"],
                    "confidence": rec["confidence"],
                }
            )
    return out


def sample_mu(fields: dict, runs: int, seed: int, mu_scale: float = 1.0, mode: str = "sampled") -> np.ndarray:
    """Effective friction coefficient for each Monte Carlo run: base friction x damage factors.

    Random numbers are drawn in a fixed order regardless of the sheet (common random numbers), so: more damage can only
    lower mu, and a lower confidence on an AI value can only lower mu, for the same seed.
    mode: 'sampled' (default), 'none' (no damage applied), 'worst' (every field at its worst row)."""
    rng = np.random.default_rng(seed)
    u_mu = rng.random(runs)
    u_f = {f: rng.random(runs) for f in FIELDS}
    mu = MU_BASE_RANGE[0] + (MU_BASE_RANGE[1] - MU_BASE_RANGE[0]) * u_mu
    for f in FIELDS:
        if mode == "none":
            break
        if mode == "worst":
            mu = mu * worst_factor(f)
            continue
        rec = fields.get(f)
        if rec is None:
            continue
        fac, _ = field_factor(f, rec["value"])
        if rec["source"] == "ai":
            # with probability (1 - confidence) the AI value is wrong: assume the field's worst row instead
            wrong = u_f[f] > rec["confidence"]
            fac = np.where(wrong, min(fac, worst_factor(f)), fac)
        mu = mu * fac
    return mu * mu_scale
