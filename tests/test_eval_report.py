"""ITERATION_013: EVAL_REPORT.md is generated from result files; every figure traces to its source."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from subsurface.api.app import app
from subsurface.evalreport import SOURCES, build_report, resolve
from subsurface.limitations import DECISION_SUPPORT, LIMITATIONS

ROOT = Path(__file__).resolve().parent.parent


def test_every_traced_figure_matches_its_source_json():
    text, facts = build_report(ROOT)
    assert len(facts) > 100
    for fact in facts:
        v = resolve(ROOT, fact)
        t = fact["text"]
        if t.endswith("%"):
            assert float(t[:-1]) == pytest.approx(100 * v, abs=0.051), fact
        elif t in ("yes", "no"):
            assert (t == "yes") == bool(v), fact
        elif re.fullmatch(r"-?\d+", t):
            assert int(t) == int(v), fact
        else:
            assert float(t) == pytest.approx(v, abs=0.0051), fact


def test_report_on_disk_is_exactly_the_generated_report():
    text, _ = build_report(ROOT)
    assert (ROOT / "EVAL_REPORT.md").read_text() == text, "run scripts/make_eval_report.py"


def test_keystone_f1_is_recomputed_from_raw_counts():
    k = json.loads((ROOT / SOURCES["partb"]).read_text())["keystone"]
    p, r = k["tp"] / (k["tp"] + k["fp"]), k["tp"] / (k["tp"] + k["fn"])
    f1 = 2 * p * r / (p + r)
    assert f1 == pytest.approx(k["f1"]) and k["n_elements"] == k["tp"] + k["fp"] + k["fn"] + k["tn"]
    assert f"{f1:.3f}" in (ROOT / "EVAL_REPORT.md").read_text()
    # per-case counts add up to the totals
    for key in ("tp", "fp", "fn", "tn"):
        assert sum(c[key] for c in k["per_case"].values()) == k[key]


def test_shoring_table_matches_a_fresh_solve_for_one_row():
    from subsurface.structure import shoring as SH
    from subsurface.structure.generator import generate

    rows = json.loads((ROOT / SOURCES["partb"]).read_text())["shoring"]
    row = next(r for r in rows if r["element"] == "roof_slab")
    r = SH.shore(generate("staged_cavity", 0), "roof_slab", {}, target=2.0)
    assert r["before"]["fos"] == pytest.approx(row["fos_before"], rel=1e-6)


def test_report_states_what_was_not_measured_and_keeps_targets_as_targets():
    text = (ROOT / "EVAL_REPORT.md").read_text()
    assert "## 7. Not measured" in text and "organizers' blind decoy was not seen" in text
    assert "Target:" in text and "not a claim" in text
    for lim in LIMITATIONS:
        assert lim["title"] in text


def test_no_wording_claims_safe_or_confirmed_in_report_or_limitations():
    bad = re.compile(
        r"\b(?:is|are|be|deemed|certified|confirmed|guaranteed)\s+safe\b|\bconfirmed (?:survivor|finding|victim)\b",
        re.I,
    )
    for blob in ((ROOT / "EVAL_REPORT.md").read_text(), DECISION_SUPPORT, *[x["text"] for x in LIMITATIONS]):
        assert not bad.search(blob)


def test_missing_result_file_is_an_error_not_an_empty_report(tmp_path):
    with pytest.raises(FileNotFoundError, match="result file missing"):
        build_report(tmp_path)


def test_limitations_endpoint_serves_the_shared_list():
    r = TestClient(app, base_url="http://127.0.0.1:8765", headers={"host": "127.0.0.1:8765"}).get(
        "/api/structure/limitations"
    )
    assert r.status_code == 200
    j = r.json()
    assert j["decision_support"] == DECISION_SUPPORT and [x["id"] for x in j["limitations"]] == [
        x["id"] for x in LIMITATIONS
    ]
