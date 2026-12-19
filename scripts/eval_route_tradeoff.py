#!/usr/bin/env python3
"""ITERATION_015 validation: invariants and sensitivity of the route risk/time ranking, on known geometry.

Writes docs/quality/eval_route_tradeoff.json and docs/quality/ROUTE_TRADEOFF_REPORT.md (the report is generated from the
JSON, never typed by hand), and refreshes tests/fixtures/routes_two_passages.json. Constants are fixed before running;
nothing is tuned. The speeds are ASSUMED, so these checks test the arithmetic and the ranking logic, not real rescuers.

Scenes: the six generator cases x seeds 0..4 (victim: the designed one for staged_cavity; for the other five the footprint
centre of all vertices at ground + 0.45 m, an assumption of this script), plus constructed scenes (labelled so): two-passage
variants and 20 seeded random corridors. Run: uv run python scripts/eval_route_tradeoff.py
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from subsurface import errors as E
from subsurface.structure import routes as RT
from subsurface.structure.constructed import random_corridor, two_passages
from subsurface.structure.generator import _BUILDERS, generate
from subsurface.structure.removal import analyze

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "docs" / "quality" / "eval_route_tradeoff.json"
OUT_MD = ROOT / "docs" / "quality" / "ROUTE_TRADEOFF_REPORT.md"
SEEDS = range(5)
K = 5
SPEEDS = {"upright": RT.SPEED_UPRIGHT_M_S, "crawl": RT.SPEED_CRAWL_M_S, "squeeze": RT.SPEED_SQUEEZE_M_S}


def _victim(sc):
    if sc.victim_m is not None:
        return tuple(sc.victim_m), "designed"
    v = np.vstack([e.vertices for e in sc.elements])
    c = (v.max(axis=0) + v.min(axis=0)) / 2
    return (float(c[0]), float(c[1]), float(sc.ground_z + 0.45)), "footprint centre"


def _routes(sc, risk, victim, speeds=None):
    for vox in (0.1, 0.2):
        try:
            return RT.find_routes(sc, risk, victim=victim, k=K, vox=vox, speeds=speeds), vox
        except E.InputValidationError as e:
            if e.code != E.GRID_TOO_LARGE:
                raise
    return None, None


def _dom(a, b):  # b beats a
    return (
        b["risk"] <= a["risk"]
        and b["time_min"]["nominal"] <= a["time_min"]["nominal"]
        and (b["risk"] < a["risk"] or b["time_min"]["nominal"] < a["time_min"]["nominal"])
    )


def check(res) -> dict[str, bool]:
    """Invariants I1..I7 recomputed independently of the server's annotation."""
    rs = res["routes"]
    ok = {}
    ok["I1"] = all(
        r["time_min"]["low"] <= r["time_min"]["nominal"] <= r["time_min"]["high"]
        and all(abs(v / 0.5 - round(v / 0.5)) < 1e-9 for v in r["time_min"].values())
        for r in rs
    )
    good = True
    for a in rs:
        for b in rs:
            ra = [k for k, v in a["regime_m"].items() if v > 0.05]
            rb = [k for k, v in b["regime_m"].items() if v > 0.05]
            if len(ra) == 1 and ra == rb and a["length_m"] > b["length_m"] + 1e-9:
                good &= a["time_min"]["nominal"] >= b["time_min"]["nominal"]
    ok["I2"] = good
    ok["I3"] = any(not any(_dom(a, b) for b in rs if b is not a) for a in rs)
    mnr, mnt = min(r["risk"] for r in rs), min(r["time_min"]["nominal"] for r in rs)
    ok["I4"] = all(
        ("safest" not in r["labels"] or r["risk"] == mnr)
        and ("fastest" not in r["labels"] or r["time_min"]["nominal"] == mnt)
        for r in rs
    )
    ok["I5"] = all(r["dominated_by"] == sorted(b["rank"] for b in rs if b is not r and _dom(r, b)) for r in rs)
    order = sorted(rs, key=lambda r: (r["score"], r["length_m"]))
    ok["I6"] = [r["rank"] for r in order] == list(range(1, len(rs) + 1)) and [r["rank"] for r in rs] == list(
        range(1, len(rs) + 1)
    )
    return ok


def _summary(res):
    rs = res["routes"]
    tr = res["tradeoff"]
    t = {r["time_min"]["nominal"] for r in rs}
    reg = {k: sum(r["regime_m"][k] for r in rs) for k in SPEEDS}
    tot = sum(reg.values()) or 1.0
    return {
        "n_routes": len(rs),
        "safest_ne_fastest": bool(tr["safest_rank"] and tr["fastest_rank"] and tr["safest_rank"] != tr["fastest_rank"]),
        "all_tie_time": len(t) == 1 and len(rs) > 1,
        "all_tie_risk": len({r["risk"] for r in rs}) == 1 and len(rs) > 1,
        "regime_share": {k: reg[k] / tot for k in reg},
        "fastest": tr["fastest_rank"],
        "front": tr["not_beaten_ranks"],
    }


def _scaled(f_up, f_cr, f_sq):
    return {"upright": SPEEDS["upright"] * f_up, "crawl": SPEEDS["crawl"] * f_cr, "squeeze": SPEEDS["squeeze"] * f_sq}


VARIANTS = {
    "all x1.3": _scaled(1.3, 1.3, 1.3), "all x0.7": _scaled(0.7, 0.7, 0.7),
    "upright x1.3": _scaled(1.3, 1, 1), "upright x0.7": _scaled(0.7, 1, 1),
    "crawl x1.3": _scaled(1, 1.3, 1), "crawl x0.7": _scaled(1, 0.7, 1),
    "squeeze x1.3": _scaled(1, 1, 1.3), "squeeze x0.7": _scaled(1, 1, 0.7),
}  # fmt: skip


def scenes():
    for case in _BUILDERS:
        for seed in SEEDS:
            sc = generate(case, seed)
            v, how = _victim(sc)
            an = analyze(sc, {}, runs=20, seed=0)
            yield f"{case}/{seed}", "generator", sc, {e["id"]: float(e["p_keystone"]) for e in an["elements"]}, v, how
    for h in (1.0, 1.2, 1.4):
        for flag in (False, True):
            sc = two_passages(height=h)
            yield (
                f"two_passages h={h} flagged={flag}",
                "constructed",
                sc,
                ({"segNL": 1.0, "segNR": 1.0} if flag else {}),
                sc.victim_m,
                "designed",
            )
    for s in range(20):
        sc = random_corridor(s)
        yield f"corridor/{s}", "constructed", sc, {}, sc.victim_m, "designed"


def run() -> dict:
    out, inv = [], Counter()
    n_with = 0
    for name, kind, sc, risk, victim, how in scenes():
        res, vox = _routes(sc, risk, victim)
        row = {"scene": name, "kind": kind, "victim": how, "voxel_m": vox}
        if res is None:
            row["outcome"] = "grid too large"
        elif not res["routes"]:
            row["outcome"] = "no_route"
        else:
            n_with += 1
            row["outcome"] = "routes"
            row["checks"] = check(res)
            r1, _ = _routes(sc, risk, victim, {k: v * 1.3 for k, v in SPEEDS.items()})
            row["checks"]["I7"] = all(
                abs(a["travel_s"] / 1.3 - b["travel_s"]) <= 0.1
                for a, b in zip(res["routes"], r1["routes"], strict=True)
            ) and [x["length_m"] for x in res["routes"]] == [x["length_m"] for x in r1["routes"]]
            row.update(_summary(res))
            for k, ok in row["checks"].items():
                inv[(k, ok)] += 1
            row["sensitivity"] = {}
            base = row
            for vn, sp in VARIANTS.items():
                alt, _ = _routes(sc, risk, victim, sp)
                same_routes = len(alt["routes"]) == len(res["routes"]) and [x["length_m"] for x in alt["routes"]] == [
                    x["length_m"] for x in res["routes"]
                ]
                s = _summary(alt)
                row["sensitivity"][vn] = {
                    "same_routes": same_routes,
                    "fastest_changed": s["fastest"] != base["fastest"],
                    "front_changed": s["front"] != base["front"],
                }
        out.append(row)
        print(row["scene"], row["outcome"], file=sys.stderr)
    withr = [r for r in out if r["outcome"] == "routes"]
    agg = {
        "scenes": len(out), "with_routes": n_with,
        "no_route": sum(r["outcome"] == "no_route" for r in out), "grid_too_large": sum(r["outcome"] == "grid too large" for r in out),
        "invariants": {k: {"holds": inv[(k, True)], "fails": inv[(k, False)]} for k in ("I1", "I2", "I3", "I4", "I5", "I6", "I7")},
        "by_kind": {},
        "sensitivity": {},
    }  # fmt: skip
    for kind in ("generator", "constructed"):
        sub = [r for r in withr if r["kind"] == kind]
        if sub:
            agg["by_kind"][kind] = {
                "with_routes": len(sub),
                "multi_route": sum(r["n_routes"] > 1 for r in sub),
                "safest_ne_fastest": sum(r["safest_ne_fastest"] for r in sub),
                "all_tie_time": sum(r["all_tie_time"] for r in sub),
                "all_tie_risk": sum(r["all_tie_risk"] for r in sub),
                "mean_regime_share": {k: sum(r["regime_share"][k] for r in sub) / len(sub) for k in SPEEDS},
            }
    for vn in VARIANTS:
        rows = [r["sensitivity"][vn] for r in withr if r["sensitivity"][vn]["same_routes"]]
        agg["sensitivity"][vn] = {
            "scenes_compared": len(rows), "fastest_changed": sum(x["fastest_changed"] for x in rows), "front_changed": sum(x["front_changed"] for x in rows),
        }  # fmt: skip
    return {"constants": {k: getattr(RT, k) for k in ("SPEED_UPRIGHT_M_S", "SPEED_CRAWL_M_S", "SPEED_SQUEEZE_M_S", "UPRIGHT_HEAD_M", "UPRIGHT_WIDTH_M", "SQUEEZE_MARGIN_M", "ENTRY_SETUP_S", "TIME_RANGE_FACTOR", "TIME_ROUND_MIN")}, "k": K, "aggregate": agg, "scenes": out}  # fmt: skip


def report(d: dict) -> str:
    a, c = d["aggregate"], d["constants"]
    L = [
        "# Route risk and time: validation report (ITERATION_015)",
        "",
        "Generated by `scripts/eval_route_tradeoff.py` from `docs/quality/eval_route_tradeoff.json`. Do not edit by hand.",
        "",
        "**What this is.** A check that the risk, time, label and dominance arithmetic behaves on known geometry. The speeds are",
        f"ASSUMED (upright {c['SPEED_UPRIGHT_M_S']}, crawl {c['SPEED_CRAWL_M_S']}, squeeze {c['SPEED_SQUEEZE_M_S']} m/s, entry allowance {c['ENTRY_SETUP_S']:g} s): not from a protocol, not measured.",
        "Nothing here says how long a real rescuer takes, and nothing here is a safety assessment.",
        "",
        "## Scenes",
        f"{a['scenes']} scenes: the six generator cases x 5 seeds and constructed scenes (two-passage variants, seeded corridors). "
        f"{a['with_routes']} gave routes, {a['no_route']} gave no route, {a['grid_too_large']} were too large for the grid at 0.1 m and 0.2 m.",
        "For the five generator cases without a designed victim the script puts the victim at the footprint centre, 0.45 m above ground (an assumption of the script); many of them give no route.",
        "",
        "## Invariants (checked by code independent of the server's annotation)",
        "| Invariant | Holds | Fails |",
        "|---|---|---|",
    ]
    names = {"I1": "I1 low <= nominal <= high, multiples of 0.5 min", "I2": "I2 within one regime a longer route is never faster",
             "I3": "I3 at least one route is not beaten", "I4": "I4 safest has the least risk, fastest the least time",
             "I5": "I5 every beaten-by list is exactly the brute-force one", "I6": "I6 rank follows the (score, length) order",
             "I7": "I7 all speeds x 1.3 divides travel time by 1.3 (0.1 s)"}  # fmt: skip
    for k, v in a["invariants"].items():
        L.append(f"| {names[k]} | {v['holds']} | {v['fails']} |")
    L += [
        "",
        "## How often the two axes disagree (reported, not tuned)",
        "| Scene kind | With routes | More than one route | Safest differs from fastest | All routes tie on time | All routes tie on risk |",
        "|---|---|---|---|---|---|",
    ]
    for kind, v in a["by_kind"].items():
        L.append(
            f"| {kind} | {v['with_routes']} | {v['multi_route']} | {v['safest_ne_fastest']} | {v['all_tie_time']} | {v['all_tie_risk']} |"
        )
    L += [
        "",
        "Mean share of route length by movement regime (a scene whose routes have no length counts as zero in every regime):",
    ]
    for kind in (k for k in ("generator", "constructed") if k in a["by_kind"]):
        s = a["by_kind"][kind]["mean_regime_share"]
        L.append(f"- {kind}: upright {s['upright']:.2f}, crawl {s['crawl']:.2f}, squeeze {s['squeeze']:.2f}")
    L += [
        "",
        "Ties on time are expected on short routes: times are rounded to 0.5 min and include a fixed entry allowance.",
        "",
        "## Sensitivity to the assumed speeds (reported, not tuned)",
        "Number of scenes (among those where the same routes were found) in which the fastest route or the not-beaten set changes when speeds change by 30%.",
        "",
        "| Speeds changed | Scenes compared | Fastest route changed | Not-beaten set changed |",
        "|---|---|---|---|",
    ]
    for vn, v in a["sensitivity"].items():
        L.append(f"| {vn} | {v['scenes_compared']} | {v['fastest_changed']} | {v['front_changed']} |")
    L += [
        "",
        "## Not validated",
        "- Real rescuer speeds, whether a route is passable in practice, the accuracy of any time.",
        "- Risk as a probability (it is an index from assumed terms).",
        "- Real collapse behaviour, the load of the rescuer on the structure, any real site.",
        "- That the search finds the best route on either axis: it minimises exposure-weighted length, so a route with less risk or less time may exist that was not found.",
        "- The generator and the solver share assumptions; constructed scenes are not generator output and make no claim about real rubble.",
        "",
    ]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite an existing result")
    ap.add_argument(
        "--report-only", action="store_true", help="rewrite the report from the recorded JSON (no scene is run)"
    )
    args = ap.parse_args()
    if args.report_only:
        OUT_MD.write_text(report(json.loads(OUT_JSON.read_text())))
        sys.exit(0)
    if OUT_JSON.exists() and not args.force:
        sys.exit(
            f"{OUT_JSON} exists; pass --force to regenerate (the constants are fixed, results are reported as measured)"
        )
    data = run()
    OUT_JSON.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    OUT_MD.write_text(report(data))
    sys.path.insert(0, str(ROOT / "scripts"))
    import save_route_fixture

    save_route_fixture.OUT.write_text(json.dumps(save_route_fixture.build(), indent=1, sort_keys=True) + "\n")
    print(json.dumps(data["aggregate"], indent=1))
