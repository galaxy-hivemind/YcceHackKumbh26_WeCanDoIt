"""Regenerate docs/quality/eval_baseline_iter001.json (the regression-guard baseline). Do this deliberately."""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from eval_localization import run_case  # noqa: E402

ROWS = [(-5.0, "white"), (-10.0, "white"), (-5.0, "flood"), (-5.0, "generator")]
CASES, OFFSET = 20, 70000


def measure() -> dict:
    out = []
    for snr, noise in ROWS:
        rs = [run_case((i, snr, noise, 0.0, False, OFFSET)) for i in range(CASES)]
        errs = [r["error_m"] for r in rs if "error_m" in r]
        out.append(
            {
                "snr": snr,
                "noise": noise,
                "detection_rate": len(errs) / CASES,
                "median_error_m": float(np.median(errs)),
                "p90_error_m": float(np.quantile(errs, 0.9)),
            }
        )
    fa = sum(run_case((i, -5.0, "white", 0.0, True, OFFSET))["status"] == "DETECTED" for i in range(CASES))
    return {"rows": out, "noise_only_false_detections": int(fa), "noise_only_cases": CASES}


if __name__ == "__main__":
    base = json.loads(Path("docs/quality/eval_baseline_iter001.json").read_text())
    base.update(measure(), cases_per_row=CASES, seed_offset=OFFSET)
    Path("docs/quality/eval_baseline_iter001.json").write_text(json.dumps(base, indent=1))
    print(json.dumps(base, indent=1))
