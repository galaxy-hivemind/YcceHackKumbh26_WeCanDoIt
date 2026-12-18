#!/usr/bin/env python3
"""Part B evaluation sweep (ITERATION_013): keystone precision/recall/F1 and post-shoring Factor of Safety.

Everything here is computed on SIMULATED scenes from our own generator. The designated truth comes from the same
rigid-block ideas as the solver, so agreement is a best case, not field performance. Results are written to
docs/quality/eval_partb.json; EVAL_REPORT.md is generated from that file (scripts/make_eval_report.py), never typed.

Usage: uv run python scripts/eval_part_b.py [--seeds 5] [--runs 30] [--out docs/quality/eval_partb.json]
"""

from __future__ import annotations

import argparse
import json
import platform
import time

from subsurface import errors as E
from subsurface.structure import removal as R
from subsurface.structure import shoring as SH
from subsurface.structure.generator import generate
from subsurface.structure.scene import Element, Scene, box_vertices

TRUTH_CASES = ("arch_with_keystone", "lintel_on_two_columns", "lean_to_slab", "pancake_stack", "staged_cavity")


def keystone_sweep(seeds: int, runs: int) -> dict:
    per_case, tot = {}, {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for case in TRUTH_CASES:
        c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "scenes": 0}
        for seed in range(seeds):
            sc = generate(case, seed)
            r = R.analyze(sc, {}, runs=runs, seed=seed)
            crit = set(sc.truth["critical"])
            c["scenes"] += 1
            for e in r["elements"]:
                red, truth = e["status"] == "red", e["id"] in crit
                key = ("tp" if truth else "fp") if red else ("fn" if truth else "tn")
                c[key] += 1
                tot[key] += 1
        per_case[case] = c
    return {"per_case": per_case, **tot, "scenes": seeds * len(TRUTH_CASES), "runs": runs, **_prf(tot)}


def _prf(t: dict) -> dict:
    p = t["tp"] / (t["tp"] + t["fp"]) if t["tp"] + t["fp"] else None
    r = t["tp"] / (t["tp"] + t["fn"]) if t["tp"] + t["fn"] else None
    f1 = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {"precision": p, "recall": r, "f1": f1, "n_elements": sum(t[k] for k in ("tp", "fp", "fn", "tn"))}


def _span(material: str, length: float, depth: float, width: float, name: str) -> Scene:
    h, wall = 1.5, 0.2
    els = [
        Element.build("wL", "block", "concrete", box_vertices((-length / 2 + wall / 2, 0, h / 2), (wall, width, h))),
        Element.build("wR", "block", "concrete", box_vertices((length / 2 - wall / 2, 0, h / 2), (wall, width, h))),
        Element.build("span", "slab", material, box_vertices((0, 0, h + depth / 2), (length, width, depth))),
    ]
    return Scene(name, 0.0, els)


def shoring_table() -> list[dict]:
    jobs: list[tuple[str, Scene, str, str]] = []
    for case, seed in (("staged_cavity", 0), ("lintel_on_two_columns", 0), ("pancake_stack", 0), ("lean_to_slab", 0)):
        sc = generate(case, seed)
        for e in sc.elements:
            if e.kind in ("slab", "beam"):
                jobs.append((f"{case} (seed {seed})", sc, e.id, "generated"))
    for mat, length, depth, width in (
        ("timber", 8.0, 0.10, 0.2),
        ("timber", 7.0, 0.08, 0.2),
        ("steel", 6.0, 0.04, 0.1),
    ):
        label = f"constructed light beam: {mat} {length} m"
        jobs.append((label, _span(mat, length, depth, width, "span"), "span", "constructed"))
    rows = []
    for label, sc, eid, kind in jobs:
        row = {"scene": label, "element": eid, "origin": kind}
        try:
            r = SH.shore(sc, eid, {}, rescuer_kg=200.0, aftershock_frac=0.10, target=2.0)
            row.update(
                material=next(e.material for e in sc.elements if e.id == eid),
                fos_before=r["before"]["fos"],
                governing_before=r["before"]["governing"],
                fos_after=r["after"]["fos"],
                governing_after=r["after"]["governing"],
                props=len(r["props"]),
                reached_target=bool(r["reached_target"]),
                modelled=True,
                warnings=len(r["warnings"]),
            )
        except E.InputValidationError as ex:
            row.update(modelled=False, reason=str(ex))
        rows.append(row)
    return rows


def timing() -> dict:
    sc = generate("staged_cavity", 0)
    out = {}
    for runs in (20, 200):
        t = time.monotonic()
        R.analyze(sc, {}, runs=runs, seed=0)
        out[f"analyze_{runs}_runs_s"] = round(time.monotonic() - t, 2)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--out", default="docs/quality/eval_partb.json")
    a = ap.parse_args()
    t0 = time.monotonic()
    out = {
        "environment": {
            "python": platform.python_version(),
            "machine": platform.machine(),
            "system": platform.system(),
        },
        "generated_with": {"script": "scripts/eval_part_b.py", "seeds": a.seeds, "runs": a.runs},
        "data": "simulated scenes from the repository generator; designated truth shares the solver's simplifications",
        "keystone": keystone_sweep(a.seeds, a.runs),
        "shoring": shoring_table(),
        "fast_mode_timing_s": timing(),
    }
    out["wall_time_s"] = round(time.monotonic() - t0, 1)
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    k = out["keystone"]
    print(
        f"keystone n={k['n_elements']} P={k['precision']} R={k['recall']} F1={k['f1']}; shoring rows={len(out['shoring'])}"
    )


if __name__ == "__main__":
    main()
