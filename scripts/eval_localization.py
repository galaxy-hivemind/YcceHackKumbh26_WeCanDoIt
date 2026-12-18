#!/usr/bin/env python3
"""Seeded evaluation sweep for ITERATION_001 (development data only; NOT the blind evaluation).

Reports, per SNR: detection rate, Euclidean error (mean/median/p90/max, metres), and coverage of the
nominal credible region. Also: noise-only false-detection rate and velocity-misspecification
sensitivity. Everything is synthetic with exact ground truth; results say nothing about real data.

Usage: uv run python scripts/eval_localization.py --cases 100 --out docs/quality/eval_iter001.json
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import chi2

from subsurface.localization.pipeline import LocalizeConfig, localize
from subsurface.localization.synth import SynthConfig, generate
from subsurface.localization.tdoa import mahalanobis_sq

SEED_OFFSET = 0


def _source(seed: int) -> tuple[float, float, float]:
    r = np.random.default_rng(10_000 + seed)
    return (float(r.uniform(-8, 8)), float(r.uniform(-8, 8)), -float(r.uniform(2, 8)))


def run_case(args: tuple) -> dict:
    seed, snr, noise_type, v_bias, noise_only, offset = args
    seed += offset
    cfg = SynthConfig(
        source_m=_source(seed),
        snr_db=snr,
        noise_type=noise_type,
        seed=seed,
        velocity_m_s=3000.0 * (1 + v_bias),
        noise_only=noise_only,
    )
    rec, gt = generate(cfg)
    res = localize(rec, LocalizeConfig(), ground_truth=gt["source_m"])
    out = {
        "seed": seed,
        "snr": snr,
        "noise": noise_type,
        "v_bias": v_bias,
        "noise_only": noise_only,
        "status": res.status,
        "runtime_s": res.runtime_s,
    }
    if res.estimate_m is not None and not noise_only:
        d2 = mahalanobis_sq(np.array(res.estimate_m), np.array(gt["source_m"]), np.array(res.covariance_m2))
        out.update(
            error_m=res.error_m,
            covered=bool(d2 <= res.credible_region["mahalanobis_threshold"]),
            semi_axes=res.credible_region["semi_axes_m"],
            m2_ratio=d2 / res.credible_region["mahalanobis_threshold"],
            depth_true=-gt["source_m"][2],
        )
    return out


def stats(errs: list[float]) -> dict:
    if not errs:
        return {"n": 0}
    a = np.array(errs)
    return {
        "n": len(a),
        "mean": float(a.mean()),
        "median": float(np.median(a)),
        "p90": float(np.percentile(a, 90)),
        "max": float(a.max()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=100)
    ap.add_argument("--noise-only-cases", type=int, default=100)
    ap.add_argument("--seed-offset", type=int, default=0, help="use a disjoint seed range (held-out check)")
    ap.add_argument("--out", default="docs/quality/eval_iter001.json")
    a = ap.parse_args()
    t0 = time.time()
    jobs = []
    for snr in (-5.0, -7.5, -10.0):
        for nt in ("white", "flood", "generator"):
            jobs += [(s, snr, nt, 0.0, False, a.seed_offset) for s in range(a.cases)]
    for bias in (-0.10, 0.10):
        jobs += [(s, -5.0, "white", bias, False, a.seed_offset) for s in range(a.cases)]
    for nt in ("white", "flood", "generator"):
        jobs += [(5000 + s, -5.0, nt, 0.0, True, a.seed_offset) for s in range(a.noise_only_cases)]
    with ProcessPoolExecutor() as ex:
        rows = list(ex.map(run_case, jobs, chunksize=8))

    def sel(**kw):
        return [r for r in rows if not r["noise_only"] and all(r[k] == v for k, v in kw.items())]

    report: dict = {
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "machine": platform.machine(),
            "system": platform.system(),
        },
        "cases_per_cell": a.cases,
        "credible_level_nominal": 0.90,
        "by_snr": {},
        "velocity_bias": {},
        "noise_only": {},
        "wall_time_s": None,
    }
    for snr in (-5.0, -7.5, -10.0):
        for nt in ("white", "flood", "generator"):
            rs = sel(snr=snr, noise=nt, v_bias=0.0)
            det = [r for r in rs if r["status"] == "DETECTED"]
            report["by_snr"][f"{snr}dB/{nt}"] = {
                "detection_rate": len(det) / len(rs),
                "error_m": stats([r["error_m"] for r in det]),
                "coverage_90": (sum(r["covered"] for r in det) / len(det)) if det else None,
                "median_largest_semi_axis_m": float(np.median([max(r["semi_axes"]) for r in det])) if det else None,
                "median_runtime_s": float(np.median([r["runtime_s"] for r in rs])),
            }
    for bias in (-0.10, 0.10):
        rs = sel(v_bias=bias)
        det = [r for r in rs if r["status"] == "DETECTED"]
        report["velocity_bias"][f"{bias:+.0%}"] = {
            "detection_rate": len(det) / len(rs),
            "error_m": stats([r["error_m"] for r in det]),
            "coverage_90": (sum(r["covered"] for r in det) / len(det)) if det else None,
        }
    for nt in ("white", "flood", "generator"):
        rs = [r for r in rows if r["noise_only"] and r["noise"] == nt]
        fa = [r for r in rs if r["status"] == "DETECTED"]
        report["noise_only"][nt] = {
            "n": len(rs),
            "false_detections": len(fa),
            "false_detection_rate": len(fa) / len(rs),
        }
    ratios = np.array([r["m2_ratio"] for r in rows if "m2_ratio" in r and r["v_bias"] == 0.0])
    report["seed_offset"] = a.seed_offset
    report["calibration"] = {
        "n": int(ratios.size),
        "m2_over_threshold_quantiles": {str(q): float(np.quantile(ratios, q)) for q in (0.5, 0.8, 0.9, 0.95, 0.99)},
        "note": "cov_inflation that gives 90% pooled coverage = the 0.9 quantile; apply only after a held-out check",
    }
    report["wall_time_s"] = time.time() - t0
    with open(a.out, "w") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    _ = chi2  # (threshold comes from each result's credible_region)


if __name__ == "__main__":
    main()
