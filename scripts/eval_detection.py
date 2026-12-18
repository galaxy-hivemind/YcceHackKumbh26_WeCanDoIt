#!/usr/bin/env python3
"""Held-out evaluation of the ITERATION_002 detector on ESC-50 fold 5 (never used for training or thresholds).

Compares, on the SAME recordings: (a) ITERATION_001 localizer alone (any coherent source = detection) and
(b) the new pipeline (line suppression + beam + knock detector) in strict and sensitive operating points.
All data is synthetic geometry + ESC-50 audio, not real through-rubble data.

    uv run python scripts/eval_detection.py --out docs/quality/eval_iter002_test.json
Refuses to overwrite an existing --out file unless --force is given.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import beta

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from subsurface.detection.analyze import decide, extract  # noqa: E402
from subsurface.detection.dataset import make_case  # noqa: E402
from subsurface.detection.detector import Detector  # noqa: E402
from subsurface.localization.pipeline import localize  # noqa: E402

SNRS = (-5.0, -7.5, -10.0)
MODES = ("strict", "sensitive", "recall")


NEAR_M = 1.5  # a hit counts as correct only within this distance of the buried source


def one(job):
    kind, seed, snr, bg, nk, tag = job
    det = Detector.load()
    c = make_case(kind, seed, "test", snr_db=snr, background=bg, noise_kind=nk)
    gt = c.truth.get("source_m")
    base = localize(c.rec, ground_truth=gt)
    ex = extract(c.rec, ground_truth=gt)
    out = {
        "tag": tag,
        "kind": kind,
        "label": c.label,
        "snr": snr,
        "cls": c.truth.get("class"),
        "baseline": base.status == "DETECTED",
        "reached": ex.features is not None,
        "err": ex.localization.error_m,
        "base_err": base.error_m,
    }
    out["baseline_near"] = bool(out["baseline"] and base.error_m is not None and base.error_m < NEAR_M)
    for mode in MODES:
        out[mode] = decide(ex, det, mode)["verdict"] == "CANDIDATE"
        # a CANDIDATE only counts as found when it is also near the true source (QA-010)
        out[f"{mode}_near"] = bool(
            out[mode] and ex.localization.error_m is not None and ex.localization.error_m < NEAR_M
        )
    return out


def ub(k: int, n: int) -> float:
    return float(beta.ppf(0.975, k + 1, n - k)) if n and k < n else 1.0  # Clopper-Pearson 95% upper bound


def lb(k: int, n: int) -> float:
    return float(beta.ppf(0.025, k, n - k + 1)) if n and k > 0 else 0.0  # Clopper-Pearson 95% lower bound


def rate(rows, key):
    n = len(rows)
    k = sum(r[key] for r in rows)
    return {"k": int(k), "n": n, "rate": k / n if n else None, "lo95": lb(int(k), n), "hi95": ub(int(k), n)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--per-cell", type=int, default=50)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists() and not a.force:
        print(f"{out} exists; use --force to overwrite")
        return 2
    n = a.per_cell
    jobs = []
    for snr in SNRS:
        for kind in ("knock_synth", "knock_real"):
            jobs += [(kind, i, snr, None, None, "knock_mixed_background") for i in range(n)]
        jobs += [("knock_synth", 5000 + i, snr, False, "flood", "knock_in_flood_noise") for i in range(n)]
    jobs += [("noise_only", i, None, None, None, "decoy") for i in range(100)]
    jobs += [("decoy_generator", i, None, None, None, "decoy") for i in range(150)]
    jobs += [("decoy_clutter", i, None, None, None, "decoy") for i in range(400)]
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as pool:
        rows = list(pool.map(one, jobs, chunksize=6))
    res: dict = {
        "environment": {
            "python": platform.python_version(),
            "machine": platform.machine(),
            "cases": len(rows),
            "wall_time_s": round(time.time() - t0),
        },
        "data": "synthetic 8-sensor geometry + ESC-50 fold 5 audio; NOT real through-rubble data",
        "knock_recall": {},
        "decoy_false_alarms": {},
        "localization_error_m": {},
    }
    for tag in ("knock_mixed_background", "knock_in_flood_noise"):
        res["knock_recall"][tag] = {}
        for snr in SNRS:
            rs = [r for r in rows if r["tag"] == tag and r["snr"] == snr]
            res["knock_recall"][tag][str(snr)] = {
                k: rate(rs, k) for k in ("baseline", *MODES, "baseline_near", *[f"{m}_near" for m in MODES])
            }
    dec = [r for r in rows if r["tag"] == "decoy"]
    groups = {
        "noise_only": [r for r in dec if r["kind"] == "noise_only"],
        "generator_decoy": [r for r in dec if r["kind"] == "decoy_generator"],
        "esc50_clutter": [r for r in dec if r["kind"] == "decoy_clutter"],
        "all_decoys": dec,
    }
    for g, rs in groups.items():
        res["decoy_false_alarms"][g] = {
            k: {**rate(rs, k), "upper95": ub(sum(r[k] for r in rs), len(rs))} for k in ("baseline", *MODES)
        }
    byc = defaultdict(list)
    for r in groups["esc50_clutter"]:
        byc[r["cls"]].append(r)
    res["clutter_false_alarms_by_class"] = {
        c: {k: rate(rs, k) for k in ("baseline", *MODES)} for c, rs in sorted(byc.items())
    }
    for mode in MODES:
        e = [r["err"] for r in rows if r["label"] == 1 and r[mode] and r["err"] is not None]
        res["localization_error_m"][mode] = (
            {"n": len(e), "median": float(np.median(e)), "p90": float(np.quantile(e, 0.9)), "max": float(np.max(e))}
            if e
            else None
        )
    out.write_text(json.dumps(res, indent=2))
    print(
        json.dumps(
            {k: res[k] for k in ("environment", "knock_recall", "decoy_false_alarms", "localization_error_m")}, indent=1
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
