"""Removal analysis, keystone map and removal ranking (ITERATION_008).

Screening estimate on simulated or entered data. It is NOT an engineering approval and says nothing about hidden damage.
A keystone here is an element whose removal makes at least one other element lose static equilibrium AND the resulting
movement is not shown to be smaller than 5 cm (see ``movement_potential``): a conservative screening rule, not a
measured
displacement.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from .. import errors as E
from . import damage
from .equilibrium import EquilibriumModel
from .scene import CONTACT_TOL_M, Scene, _bad

DISPLACEMENT_LIMIT_M = 0.05  # rubric threshold for "keystone removal displacement"
RED_SHARE = 0.20
AMBER_SHARE = 0.05
MU_GRID = np.round(np.arange(0.05, 0.801, 0.05), 3)
WHATIF_MU_MAX = float(MU_GRID[-1])  # beyond the sampled and justified friction range the result is refused
MAX_RUNS = 1000
TIME_BUDGET_S = 90.0
WEIGHTS = {"p_keystone": 1.0, "fallen_mass": 0.5, "margin_loss": 0.3, "effort": 0.05}
NOTICE = (
    "Screening estimate on simulated or entered data. 'Lower risk to remove first' is a ranking, not a safety "
    "statement. Not an engineering approval."
)
SEV_ORDER = {"red": 2, "amber": 1, "green": 0}


@dataclass
class Outcome:
    removed: str
    fallen: list[str]
    fallen_mass_kg: float
    movement_potential_m: float | None  # None = unknown (a block loses equilibrium while resting on something)
    keystone: bool
    margin_ratio: float


def movement_potential(scene: Scene, fallen: set[int], removed: set[int]) -> float | None:
    """Upper bound of the vertical movement of the blocks that lose equilibrium: the free drop to the next surface below
    (a block not itself falling, or the ground). None if a falling block currently rests on something (it would slide or
    tip first, and we do not bound that): treated as exceeding the limit."""
    els = scene.elements
    worst = 0.0
    for b in fallen:
        bottom = els[b].vertices[:, 2].min()
        blo, bhi = els[b].aabb()
        floor = scene.ground_z
        for k, o in enumerate(els):
            if k == b or k in fallen or k in removed:
                continue
            olo, ohi = o.aabb()
            if (
                blo[0] < ohi[0]
                and olo[0] < bhi[0]
                and blo[1] < ohi[1]
                and olo[1] < bhi[1]
                and ohi[2] <= bottom + CONTACT_TOL_M
            ):
                floor = max(floor, ohi[2])
        d = bottom - floor
        if d <= CONTACT_TOL_M:
            return None
        worst = max(worst, d)
    return float(worst)


class Analyzer:
    def __init__(self, scene: Scene, budget_s: float = TIME_BUDGET_S):
        self.scene = scene
        self.t0 = time.monotonic()
        self.model = EquilibriumModel(scene, deadline=self.t0 + budget_s)
        self.ids = [e.id for e in scene.elements]
        self._intact: dict[float, np.ndarray] = {}

    def intact(self, mu: float) -> np.ndarray:
        key = round(float(mu), 6)
        if key not in self._intact:
            self._intact[key] = self.model.standing_set(mu)
        return self._intact[key]

    def removal(self, x: int, mu: float) -> Outcome:
        m = self.model
        s0 = self.intact(mu)
        if not s0[x]:
            return Outcome(self.ids[x], [], 0.0, 0.0, False, 1.0)
        s1 = m.standing_set(mu, removed=frozenset([x]), start=s0)
        fallen = [i for i in range(m.nb) if s0[i] and not s1[i] and i != x]
        mass = float(sum(self.scene.elements[i].mass_kg for i in fallen))
        if fallen:
            mv = movement_potential(self.scene, set(fallen), {x})
            keystone = bool(mv is None or mv >= DISPLACEMENT_LIMIT_M)
            ratio = 0.0
        else:
            mv, keystone = 0.0, False
            before, after = m.margin(s0, mu), m.margin(s1, mu)
            # no reserve before means nothing to lose but also nothing to spare: never read it as "no loss"
            ratio = 0.0 if before <= 1e-9 else float(min(1.0, after / before))
        return Outcome(self.ids[x], [self.ids[i] for i in fallen], mass, mv, keystone, ratio)


def _status(p: float) -> str:
    return "red" if p >= RED_SHARE else "amber" if p >= AMBER_SHARE else "green"


def _risk(p: float, mass_frac: float, margin_ratio: float, effort: float) -> float:
    w = WEIGHTS
    return (
        w["p_keystone"] * p
        + w["fallen_mass"] * mass_frac
        + w["margin_loss"] * (1.0 - margin_ratio)
        + w["effort"] * effort
    )


def analyze(scene: Scene, sheet_fields: dict | None = None, runs: int = 200, seed: int = 0) -> dict:
    """Keystone map and removal ranking. ``sheet_fields`` is ``Sheet.fields`` (value/source/confidence records)."""
    if isinstance(runs, bool) or not isinstance(runs, int) or not (10 <= runs <= MAX_RUNS):
        raise _bad(f"runs must be an integer from 10 to {MAX_RUNS}", E.BAD_PARAMETER)
    fields = sheet_fields or {}
    an = Analyzer(scene)
    n = an.model.nb
    mus = damage.sample_mu(fields, runs, seed)
    mu_nom = float(np.median(mus))
    # outcome table on the friction grid: keystone flag of every removal at every grid mu that some run falls on
    # (lookup, conservative: the nearest grid value below the sampled mu is used; below the grid, the grid minimum).
    # Where the intact structure already fails, every element is flagged (see below).
    idx = np.clip(np.searchsorted(MU_GRID, mus, side="right") - 1, 0, len(MU_GRID) - 1)
    table = np.zeros((n, len(MU_GRID)), dtype=bool)
    intact_ok = np.zeros(len(MU_GRID), dtype=bool)
    for k in sorted(set(int(i) for i in idx)):
        mu = float(MU_GRID[k])
        intact_ok[k] = bool(an.intact(mu).all())
        if not intact_ok[k]:
            # The intact structure already loses blocks at this friction. Removing anything from a structure that is
            # failing is not "safe", so every element counts as a keystone in such runs (damage must never read safer).
            table[:, k] = True
            continue
        for x in range(n):
            table[x, k] = an.removal(x, mu).keystone
    p = table[:, idx].mean(axis=1)
    intact_share = float(intact_ok[idx].mean())
    nominal = [an.removal(x, mu_nom) for x in range(n)]
    masses = np.array([e.mass_kg for e in scene.elements])
    total = float(masses.sum())
    # a piece that does not even stay in place at typical friction is flagged red (never a low-risk reading)
    p = np.where(an.intact(mu_nom), p, 1.0)
    risk = np.array(
        [
            _risk(p[x], nominal[x].fallen_mass_kg / total, nominal[x].margin_ratio, masses[x] / masses.max())
            for x in range(n)
        ]
    )
    order = list(np.argsort(risk, kind="stable"))
    rank_of = {int(x): r + 1 for r, x in enumerate(order)}
    low_conf = sorted(
        f for f, rec in fields.items() if rec["source"] == "ai" and rec["confidence"] < 0.6 and f in damage.FIELDS
    )

    def reason(x: int) -> str:
        o = nominal[x]
        pct = round(100 * p[x])
        if not an.intact(mu_nom)[x]:
            return "Already unstable: this piece does not stay in place at typical friction, even before removal."
        if o.fallen:
            mv = (
                "movement not bounded (treated as 5 cm or more)"
                if o.movement_potential_m is None
                else f"free drop up to {o.movement_potential_m:.2f} m"
            )
            return (
                f"Keystone in {pct}% of runs. At typical friction, removal drops {len(o.fallen)} element(s) "
                f"({o.fallen_mass_kg:.0f} kg); {mv}."
            )
        loss = round(100 * (1 - o.margin_ratio))
        base = f"No element loses support at typical friction; load reserve falls by {loss}%."
        return (f"Keystone in {pct}% of runs. " if p[x] > 0 else "Not a keystone in any run. ") + base

    elements = []
    for x in range(n):
        o = nominal[x]
        elements.append(
            {
                "id": an.ids[x],
                "status": _status(float(p[x])),
                "p_keystone": round(float(p[x]), 4),
                "rank": rank_of[x],
                "risk": round(float(risk[x]), 4),
                "fallen": o.fallen,
                "fallen_mass_kg": round(o.fallen_mass_kg, 1),
                "movement_potential_m": None if o.movement_potential_m is None else round(o.movement_potential_m, 3),
                "movement_unknown": o.fallen != [] and o.movement_potential_m is None,
                "margin_ratio": round(o.margin_ratio, 4),
                "mass_kg": round(float(masses[x]), 1),
                "reason": reason(x),
                "low_confidence_inputs": low_conf,
                "intact_standing": bool(an.intact(mu_nom)[x]),
            }
        )
    ranking = [elements[int(x)] for x in order]
    sens = _sensitivity(fields, runs, seed, table, idx, risk, nominal, masses, total, order)
    return {
        "elements": elements,
        "ranking": ranking,
        "sensitivity": sens,
        "settings": {
            "runs": runs,
            "seed": seed,
            "mu_nominal": round(mu_nom, 4),
            "mu_range_sampled": [round(float(mus.min()), 3), round(float(mus.max()), 3)],
            "red_share": RED_SHARE,
            "amber_share": AMBER_SHARE,
            "displacement_limit_m": DISPLACEMENT_LIMIT_M,
            "weights": WEIGHTS,
            "mu_grid": MU_GRID.tolist(),
            "n_contacts_modelled": len(an.model.contacts),
            "contacts_skipped": an.model.skipped,
        },
        "intact_stands_share": round(intact_share, 4),
        "damage_applied": damage.describe(fields),
        "damage_table_status": damage.REVIEW_STATUS,
        "low_confidence_inputs": low_conf,
        "elapsed_s": round(time.monotonic() - an.t0, 2),
        "notice": NOTICE,
    }


def _sensitivity(fields, runs, seed, table, idx, risk, nominal, masses, total, order) -> dict:
    """Does the top-3 survive other friction and damage assumptions? Re-ranks with changed mu samples (lookup only)."""
    base_top = [int(x) for x in order[:3]]
    variants = {
        "friction x0.8": dict(mu_scale=0.8),
        "friction x0.9": dict(mu_scale=0.9),
        "friction x1.1": dict(mu_scale=1.1),
        "friction x1.2": dict(mu_scale=1.2),
        "no damage applied": dict(mode="none"),
        "worst damage on every field": dict(mode="worst"),
    }
    n = table.shape[0]
    hits = {x: 0 for x in base_top}
    detail = {}
    for name, kw in variants.items():
        mus = damage.sample_mu(fields, runs, seed, **kw)
        ix = np.clip(np.searchsorted(MU_GRID, mus, side="right") - 1, 0, len(MU_GRID) - 1)
        p = table[:, ix].mean(axis=1)
        r = np.array(
            [
                _risk(p[x], nominal[x].fallen_mass_kg / total, nominal[x].margin_ratio, masses[x] / masses.max())
                for x in range(n)
            ]
        )
        top = [int(x) for x in np.argsort(r, kind="stable")[:3]]
        detail[name] = top
        for x in base_top:
            hits[x] += x in top
    return {
        "variants": len(variants),
        "top3_share": {str(x): round(hits[x] / len(variants), 3) for x in base_top},
        "top3_by_variant_index": detail,
    }


def whatif(scene: Scene, element_id: str, mu: float = 0.6) -> dict:
    """Virtually remove one element at a given friction and list what loses support."""
    an = Analyzer(scene, budget_s=30.0)
    try:
        x = an.ids.index(element_id)
    except ValueError:
        raise _bad(f"unknown element '{element_id}'", E.BAD_PARAMETER) from None
    if isinstance(mu, bool) or not isinstance(mu, (int, float)) or not (0.05 <= float(mu) <= WHATIF_MU_MAX):
        raise _bad(f"mu must be between 0.05 and {WHATIF_MU_MAX:g} (the sampled friction range)", E.BAD_PARAMETER)
    mu = float(mu)
    o = an.removal(x, mu)
    s0 = an.intact(mu)
    return {
        "removed": element_id,
        "mu": mu,
        "fallen": o.fallen,
        "fallen_mass_kg": round(o.fallen_mass_kg, 1),
        "keystone": o.keystone,
        "movement_potential_m": None if o.movement_potential_m is None else round(o.movement_potential_m, 3),
        "movement_unknown": bool(o.fallen) and o.movement_potential_m is None,
        "margin_ratio": round(o.margin_ratio, 4),
        "already_fallen_at_this_friction": [an.ids[i] for i in range(len(s0)) if not s0[i]],
        "mu_in_sampled_range": bool(damage.MU_BASE_RANGE[0] * 0.5 <= mu <= damage.MU_BASE_RANGE[1]),
        "damage_table_status": damage.REVIEW_STATUS,
        "notice": "Screening estimate on simulated or entered data; not an engineering approval.",
    }
