"""The route trade-off report is generated from the recorded JSON; every figure in it is the recorded one."""

import importlib.util
import json
from pathlib import Path

from subsurface.structure import routes as RT

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "docs/quality/eval_route_tradeoff.json").read_text())


def _script():
    spec = importlib.util.spec_from_file_location("evalrt", ROOT / "scripts/eval_route_tradeoff.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_report_on_disk_is_the_one_generated_from_the_json():
    assert (ROOT / "docs/quality/ROUTE_TRADEOFF_REPORT.md").read_text() == _script().report(DATA)


def test_recorded_constants_are_the_ones_in_the_code():
    for k, v in DATA["constants"].items():
        assert getattr(RT, k) == v, f"{k}: the validation was run with a different constant"


def test_every_invariant_held_on_every_scene_with_routes():
    a = DATA["aggregate"]
    for name, v in a["invariants"].items():
        assert v["fails"] == 0, f"{name} failed on {v['fails']} scene(s): log it as a bug, do not tune it away"
        assert v["holds"] == a["with_routes"]


def test_figures_in_the_report_equal_the_json():
    text = (ROOT / "docs/quality/ROUTE_TRADEOFF_REPORT.md").read_text()
    a = DATA["aggregate"]
    assert f"{a['scenes']} scenes" in text and f"{a['with_routes']} gave routes" in text
    for kind, v in a["by_kind"].items():
        assert (
            f"| {kind} | {v['with_routes']} | {v['multi_route']} | {v['safest_ne_fastest']} | {v['all_tie_time']} | {v['all_tie_risk']} |"
            in text
        )
    assert "## Not validated" in text and "Real rescuer speeds" in text


def test_the_saved_fixture_matches_the_scene_it_names():
    saved = json.loads((ROOT / "tests/fixtures/routes_two_passages.json").read_text())
    assert saved["tradeoff"]["safest_rank"] != saved["tradeoff"]["fastest_rank"]
