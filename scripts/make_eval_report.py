#!/usr/bin/env python3
"""Write EVAL_REPORT.md from the recorded result files (ITERATION_013). Usage: uv run python scripts/make_eval_report.py"""

from pathlib import Path

from subsurface.evalreport import build_report

root = Path(__file__).resolve().parent.parent
text, facts = build_report(root)
(root / "EVAL_REPORT.md").write_text(text)
print(f"EVAL_REPORT.md written: {len(text.splitlines())} lines, {len(facts)} traced values")
