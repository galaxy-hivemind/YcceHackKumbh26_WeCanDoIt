"""Regression guard: a seeded mini-sweep must not get worse than the recorded baseline (criterion 3).

Baseline: docs/quality/eval_baseline_iter001.json (synthetic data). Tolerances allow platform float noise
but not a real accuracy or detection regression."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_localization import run_case  # noqa: E402

BASE = json.loads((ROOT / "docs/quality/eval_baseline_iter001.json").read_text())


@pytest.mark.slow
@pytest.mark.parametrize("row", BASE["rows"], ids=lambda r: f"{r['snr']}dB-{r['noise']}")
def test_accuracy_and_detection_do_not_regress(row):
    n, off = BASE["cases_per_row"], BASE["seed_offset"]
    rs = [run_case((i, row["snr"], row["noise"], 0.0, False, off)) for i in range(n)]
    errs = [r["error_m"] for r in rs if "error_m" in r]
    assert len(errs) / n >= row["detection_rate"] - 0.1
    assert float(np.median(errs)) <= row["median_error_m"] * 1.5 + 0.05
    assert float(np.quantile(errs, 0.9)) <= row["p90_error_m"] * 1.5 + 0.1


@pytest.mark.slow
def test_noise_only_false_detections_do_not_regress():
    n, off = BASE["noise_only_cases"], BASE["seed_offset"]
    fa = sum(run_case((i, -5.0, "white", 0.0, True, off))["status"] == "DETECTED" for i in range(n))
    assert fa <= BASE["noise_only_false_detections"]
