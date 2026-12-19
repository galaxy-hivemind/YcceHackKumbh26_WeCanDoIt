"""ITERATION_014: per-tile overlay output, grid validation, and the pinned reliability numbers."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_perception import _b64, _client, _fixed, _sid, _textured

from subsurface.perception import service as S

ROOT = Path(__file__).resolve().parent.parent
CLS = ("spalling", "exposed_rebar", "corrosion_stain")


class Fake:
    """A model whose per-tile defect probabilities are given directly (n, 5)."""

    def __init__(self, pd):
        self.pd = np.asarray(pd, np.float32)

    def predict(self, patches):
        assert len(patches) == len(self.pd)
        return {"defects": self.pd, "material": np.full((len(self.pd), 4), 0.25, np.float32)}


def _pd(n, hits=None):
    """Probabilities 0.1 everywhere; hits = {(tile index, class name): p}."""
    pd = np.full((n, 5), 0.1, np.float32)
    for (i, name), p in (hits or {}).items():
        pd[i, S.DEFECTS.index(name)] = p
    return pd


def _grid(cols, rows):
    n = min(cols * rows, S.MAX_PATCHES)
    return cols, rows, S.stride_ids(cols * rows, n)


# ---- stride rule shared with the browser ----------------------------------------------------------------------------------
def test_stride_ids_match_the_shared_fixture_used_by_the_frontend_test():
    d = json.loads((ROOT / "tests/fixtures/stride_cases.json").read_text())
    for c in d["cases"]:
        assert S.stride_ids(c["total"], c["take"]) == c["ids"]
        assert c["ids"] == sorted(set(c["ids"])) and c["ids"][-1] < c["total"]
    assert S.stride_ids(225, 192)[:4] == [0, 1, 2, 3] and 192 == len(S.stride_ids(225, 192))
    with pytest.raises(ValueError):
        S.stride_ids(10, 11)


# ---- validate_grid ---------------------------------------------------------------------------------------------------------
def test_validate_grid_accepts_a_correct_strided_set():
    cols, rows, ids = _grid(15, 15)
    assert S.validate_grid(cols, rows, ids, 192) == (15, 15, ids)
    assert S.validate_grid(4, 5, list(range(20)), 20)[2] == list(range(20))


@pytest.mark.parametrize(
    "cols,rows,ids,n",
    [
        (0, 5, [0], 1),
        (16, 5, list(range(80)), 80),
        (-3, 5, [0], 1),
        (4, 5, list(range(19)), 20),  # wrong length
        (4, 5, list(range(20)), 19),  # n does not match the grid
        (4, 5, [-1] + list(range(1, 20)), 20),
        (4, 5, list(range(19)) + [20], 20),  # id == cols*rows
        (4, 5, [0, 0] + list(range(2, 20)), 20),  # duplicate
        (4, 5, [1, 0] + list(range(2, 20)), 20),  # unsorted
        (4, 5, [True] + list(range(1, 20)), 20),  # bool
        (4, 5, [0.0] + list(range(1, 20)), 20),  # float
        (4, 5, ["0"] + list(range(1, 20)), 20),
        (4, 5, [None] + list(range(1, 20)), 20),
        (4, 5, list(range(19)) + [10**9], 20),
        (True, 5, list(range(20)), 20),
        (4.0, 5, list(range(20)), 20),
        (15, 15, list(range(5000)), 5000),
        (4, 5, "0123", 4),
        (4, 5, None, 20),
    ],
)
def test_validate_grid_rejects_hostile_values(cols, rows, ids, n):
    with pytest.raises(Exception) as e:  # noqa: PT011 - typed InputValidationError
        S.validate_grid(cols, rows, ids, n)
    assert getattr(e.value, "code", None) in {"BAD_PARAMETER", "SHAPE_MISMATCH"}


# ---- build_overlay by hand --------------------------------------------------------------------------------------------------
def test_tile_row_and_column_from_the_id_on_a_hand_computed_5_by_4_grid():
    grid = (5, 4, list(range(20)))
    pd = _pd(20, {(7, "spalling"): 0.82, (12, "spalling"): 0.7, (19, "spalling"): 0.99, (3, "spalling"): 0.6999})
    ov = S.build_overlay(pd, grid, {c: None for c in CLS})
    sp = ov["classes"][0]
    assert sp["class"] == "spalling" and sp["shown"] and sp["n_hits"] == 3
    assert sp["tiles"] == [
        {"id": 7, "row": 1, "col": 2, "p": 0.82},
        {"id": 12, "row": 2, "col": 2, "p": 0.7},
        {"id": 19, "row": 3, "col": 4, "p": 0.99},
    ]
    assert ov["grid_cols"] == 5 and ov["grid_rows"] == 4 and ov["n_examined"] == 20 and ov["n_grid_cells"] == 20
    assert [c["class"] for c in ov["classes"]] == list(CLS)  # never cracks or efflorescence


def test_strided_ids_map_to_their_grid_cells_not_to_their_position_in_the_list():
    grid = _grid(15, 15)  # 225 cells, 192 examined
    ids = grid[2]
    pd = _pd(192, {(100, "exposed_rebar"): 0.9})
    t = S.build_overlay(pd, grid, {c: None for c in CLS})["classes"][1]["tiles"][0]
    assert t["id"] == ids[100] and (t["row"], t["col"]) == divmod(ids[100], 15)


def test_a_hidden_class_lists_no_tiles_but_reports_the_count_and_reason():
    grid = (5, 4, list(range(20)))
    pd = _pd(20, {(1, "spalling"): 0.9})
    ov = S.build_overlay(pd, grid, {"spalling": "not enough tiles", "exposed_rebar": None, "corrosion_stain": None})
    sp = ov["classes"][0]
    assert not sp["shown"] and sp["tiles"] == [] and sp["n_hits"] == 1 and sp["reason"] == "not enough tiles"


# ---- through perceive() -----------------------------------------------------------------------------------------------------
def test_listed_tiles_equal_the_model_output_at_or_above_the_tile_threshold():
    n = 150
    rng = np.random.default_rng(5)
    pd = rng.uniform(0, 1, (n, 5)).astype(np.float32)
    r = S.perceive(Fake(pd), _textured(n), threshold=0.55, grid=_grid(15, 10))
    ov = r["overlay"]
    for c in ov["classes"]:
        j = S.DEFECTS.index(c["class"])
        want = [(i, round(float(pd[i, j]), 3)) for i in range(n) if pd[i, j] >= S.TILE_THRESHOLD]
        assert c["n_hits"] == len(want)
        if c["shown"]:
            assert [(t["id"], t["p"]) for t in c["tiles"]] == want
            assert [t["id"] for t in c["tiles"]] == sorted(t["id"] for t in c["tiles"])
        else:
            assert c["tiles"] == []
    assert any(c["shown"] for c in ov["classes"])  # 30 % of 150 tiles are hits for every class


def test_the_whole_photo_rule_gates_the_shading_and_says_why():
    n = 150
    # spalling needs 5 tiles: give it 4 hits; rebar gets 6; corrosion needs one
    hits = {(i, "spalling"): 0.9 for i in range(4)} | {(i, "exposed_rebar"): 0.9 for i in range(6)}
    r = S.perceive(Fake(_pd(n, hits | {(9, "corrosion_stain"): 0.95})), _textured(n), grid=_grid(15, 10))
    by = {c["class"]: c for c in r["overlay"]["classes"]}
    assert (
        not by["spalling"]["shown"]
        and by["spalling"]["n_hits"] == 4
        and "at least 5 are needed" in by["spalling"]["reason"]
    )
    assert by["exposed_rebar"]["shown"] and len(by["exposed_rebar"]["tiles"]) == 6
    assert by["corrosion_stain"]["shown"] and [t["id"] for t in by["corrosion_stain"]["tiles"]] == [9]


def test_a_minimum_precision_above_the_measured_value_removes_the_shading():
    n = 150
    hits = {(i, "spalling"): 0.9 for i in range(8)}
    r = S.perceive(Fake(_pd(n, hits)), _textured(n), threshold=0.78, grid=_grid(15, 10))  # spalling precision is 0.7568
    sp = r["overlay"]["classes"][0]
    assert not sp["shown"] and sp["tiles"] == [] and "below the minimum you set" in sp["reason"]
    assert next(s for s in r["suggestions"] if s["field"] == "spalling")["status"] == "ask_the_soldier"


def test_photos_outside_the_measured_tile_range_and_unusable_photos_show_nothing():
    for n, grid in ((74, _grid(37, 2)[0:2] + (list(range(74)),)), (20, (5, 4, list(range(20))))):
        hits = {(i, "spalling"): 0.95 for i in range(n)}
        r = S.perceive(Fake(_pd(n, hits)), _textured(n), grid=grid)
        assert all(
            not c["shown"] and c["tiles"] == [] and "only measured" in c["reason"] for c in r["overlay"]["classes"]
        )
    r = S.perceive(Fake(_pd(100)), np.zeros((100, 32, 32, 3), np.uint8), grid=_grid(10, 10))
    assert all(not c["shown"] and "not usable" in c["reason"] for c in r["overlay"]["classes"])
    assert r["suggestions"] == []


def test_cracks_and_efflorescence_are_never_in_the_overlay_even_at_probability_099():
    n = 150
    hits = {(i, "crack"): 0.99 for i in range(n)} | {(i, "efflorescence"): 0.99 for i in range(n)}
    r = S.perceive(Fake(_pd(n, hits)), _textured(n), grid=_grid(15, 10))
    assert [c["class"] for c in r["overlay"]["classes"]] == list(CLS)
    assert "crack" not in json.dumps(r["overlay"]["classes"]) and "efflorescence" not in json.dumps(
        r["overlay"]["classes"]
    )


def test_without_a_grid_the_response_is_the_010_response_with_overlay_null_and_identical_otherwise():
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    a = S.perceive(p, _textured(100))
    b = S.perceive(p, _textured(100), grid=_grid(10, 10))
    assert a["overlay"] is None and b["overlay"] is not None
    assert {k: v for k, v in b.items() if k != "overlay"} == {k: v for k, v in a.items() if k != "overlay"}


def test_the_overlay_is_deterministic():
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    x = _textured(150)
    assert S.perceive(p, x, grid=_grid(15, 10)) == S.perceive(p, x, grid=_grid(15, 10))


def test_pinned_overlay_precision_equals_the_recorded_test_split_evaluation():
    d = json.loads((ROOT / "docs/quality/eval_overlay.json").read_text())
    assert d["split"] == "test"
    for cls in CLS:
        e, c = d["classes"][cls], S.OVERLAY_PRECISION[cls]
        assert c["value"] == pytest.approx(e["overlay_precision"], abs=5e-5)
        assert list(c["ci95"]) == e["overlay_precision_ci95"]
        assert c["n_tiles"] == e["n_shaded_tiles"] and c["n_photos"] == e["n_photos_with_shading"]
    assert d["tile_threshold"] == S.TILE_THRESHOLD


def test_the_caveat_states_the_overlay_recall_range_from_the_recorded_evaluation_and_the_no_crack_statement():
    d = json.loads((ROOT / "docs/quality/eval_overlay.json").read_text())["classes"]
    rec = [d[c]["overlay_recall"] for c in CLS]
    assert f"about {min(rec) * 100:.0f}% to {max(rec) * 100:.0f}%" in S.OVERLAY_CAVEAT
    assert "Cracks are not detected" in S.OVERLAY_CAVEAT and "Unshaded does not mean undamaged" in S.OVERLAY_CAVEAT


# ---- API ---------------------------------------------------------------------------------------------------------------------
def _body(n=150, cols=15, rows=10, **kw):
    ids = S.stride_ids(cols * rows, n)
    return {
        "n_patches": n,
        "size": 32,
        "patches_b64": _b64(_textured(n)),
        "threshold": 0.7,
        "grid_cols": cols,
        "grid_rows": rows,
        "tile_ids": ids,
    } | kw


@pytest.fixture
def fixed_model(monkeypatch):
    from subsurface.api import structure as api_structure

    monkeypatch.setattr(api_structure, "_perceiver", _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0]))


def test_api_returns_the_overlay_and_does_not_touch_the_sheet(fixed_model):
    c = _client()
    sid = _sid(c)
    r = c.post(f"/api/structure/{sid}/perceive", json=_body())
    assert r.status_code == 200
    ov = r.json()["overlay"]
    assert ov["grid_cols"] == 15 and all(c["shown"] and len(c["tiles"]) == 150 for c in ov["classes"])
    assert len(r.content) < 40_000
    assert c.get(f"/api/structure/{sid}").json()["sheet"]["fields"] == {}


def test_api_without_a_grid_still_works_and_overlay_is_null(fixed_model):
    c = _client()
    sid = _sid(c)
    b = _body()
    for k in ("grid_cols", "grid_rows", "tile_ids"):
        del b[k]
    r = c.post(f"/api/structure/{sid}/perceive", json=b)
    assert r.status_code == 200 and r.json()["overlay"] is None


def test_api_rejects_partial_and_hostile_grids_with_typed_errors_and_never_500(fixed_model):
    c = _client()
    sid = _sid(c)
    cases = [
        {"tile_ids": None},
        {"grid_cols": None},
        {"grid_cols": 0},
        {"grid_cols": 16, "grid_rows": 10},
        {"grid_rows": True},
        {"grid_cols": "15"},
        {"grid_cols": 15.5},
        {"tile_ids": [0] * 150},
        {"tile_ids": list(range(149, -1, -1))},
        {"tile_ids": list(range(149)) + [150]},
        {"tile_ids": list(range(150))[:-1]},
        {"tile_ids": ["a"] * 150},
        {"tile_ids": [True] * 150},
        {"tile_ids": list(range(5000))},
        {"extra": 1},
    ]
    for patch in cases:
        r = c.post(f"/api/structure/{sid}/perceive", json=_body() | patch)
        assert r.status_code in (400, 422), (patch, r.status_code)
        assert r.json().get("detail") is not None or r.json().get("code")
    ok = c.post(f"/api/structure/{sid}/perceive", json=_body())  # still healthy afterwards
    assert ok.status_code == 200


def test_api_grid_must_match_the_patch_count(fixed_model):
    c = _client()
    sid = _sid(c)
    r = c.post(f"/api/structure/{sid}/perceive", json=_body(n=100, cols=15, rows=10))  # 150 cells need 150 patches
    assert r.status_code in (400, 422)


def test_non_finite_numbers_in_the_body_are_refused_with_422_not_500(fixed_model):
    c = _client()
    sid = _sid(c)
    ok = json.dumps(_body())
    for raw in (
        ok.replace('"tile_ids": [0,', '"tile_ids": [NaN,'),
        ok.replace('"grid_cols": 15', '"grid_cols": Infinity'),
        ok.replace('"n_patches": 150', '"n_patches": NaN'),
    ):
        assert raw != ok
        r = c.post(f"/api/structure/{sid}/perceive", content=raw, headers={"content-type": "application/json"})
        assert r.status_code == 422, raw[:60]
        assert "NaN" not in r.text and "Infinity" not in r.text  # the offending input is not echoed
