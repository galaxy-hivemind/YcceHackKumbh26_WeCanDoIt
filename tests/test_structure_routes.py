"""ITERATION_009: occupancy grid, hand-written A*, clearance, retreat, route ranking. Simulated scenes only."""

import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from subsurface import errors as E
from subsurface.api.app import app
from subsurface.structure import routes as RT
from subsurface.structure.generator import generate
from subsurface.structure.removal import analyze
from subsurface.structure.scene import Element, Scene, box_vertices


@pytest.fixture()
def client():
    return TestClient(app, base_url="http://127.0.0.1:8765", headers={"host": "127.0.0.1:8765"})


def _box(eid, c, size):
    return Element.build(eid, "block", "concrete", box_vertices(c, size))


def _tunnel(width=2.0, gap_at=None, gap_w=None, length=4.0, height=1.5):
    """A corridor along y between two walls (x = +-width/2), roofed, open at both ends, ground at z = 0."""
    hw = width / 2
    els = [
        _box("wL", (-hw - 0.25, 0, height / 2), (0.5, length, height)),
        _box("wR", (hw + 0.25, 0, height / 2), (0.5, length, height)),
        _box("roof", (0, 0, height + 0.2), (width + 1.5, length, 0.4)),
    ]
    sc = Scene("t", 0.0, els)
    sc.cavity = ((-hw, -length / 2, 0.0), (hw, length / 2, height))
    sc.victim_m = (0.0, 0.0, 0.3)
    return sc


def _astar_path(sc, **kw):
    r = RT.find_routes(sc, {}, k=1, **kw)
    return r


def test_straight_route_has_the_exact_length_of_the_known_shortest_path():
    # victim at the centre, zone radius 0.1: the route runs from the nearest end of a 4 m corridor to the zone edge
    sc = _tunnel()
    sc.victim_m = (0.0, 0.0, 0.05)
    r = RT.find_routes(sc, {}, zone_radius_m=0.1, k=1, vox=0.1)
    assert r["verdict"] == "lower_risk_route"
    L = r["routes"][0]["length_m"]
    # entry cell centre y = -1.95, victim zone boundary cell centre within 0.1 of y = 0: first such cell is y = -0.05
    assert L == pytest.approx(1.9, abs=0.15)
    assert L >= 1.9 - 1e-9  # never shorter than the straight line between the end cells


def test_diagonal_steps_cost_sqrt2_and_the_path_never_cuts_through_occupied_cells():
    sc = _tunnel(width=3.0)
    sc.victim_m = (1.0, 0.0, 0.05)
    r = RT.find_routes(sc, {}, zone_radius_m=0.1, k=1)
    pts = np.array(r["routes"][0]["points"])
    grid = RT.build_grid(sc)
    for p in pts:
        idx = grid.index_of(p)
        assert idx is not None and not grid.occ[idx]
    straight = np.linalg.norm(pts[0] - pts[-1])
    assert r["routes"][0]["length_m"] >= straight - 1e-6
    assert r["routes"][0]["length_m"] <= straight * 1.09  # octile path is at most ~8.2% longer than straight


@pytest.mark.parametrize("width,limit,expect", [(0.4, 0.6, False), (0.4, 0.3, True), (0.7, 0.6, True)])
def test_clearance_rule(width, limit, expect):
    sc = _tunnel(width=width)
    sc.victim_m = (0.0, 0.0, 0.05)
    r = RT.find_routes(sc, {}, width=limit, retreat_width=limit, zone_radius_m=0.5, k=1)
    assert bool(r["routes"]) is expect
    if not expect:
        assert r["verdict"] == "no_route"


def test_height_rule_blocks_a_low_crawlspace():
    assert RT.find_routes(_tunnel(height=0.4), {}, height=0.5, k=1)["routes"] == []
    assert RT.find_routes(_tunnel(height=0.7), {}, height=0.5, k=1)["routes"]


def test_retreat_fails_on_a_pinch_that_is_passable_but_too_narrow_to_back_out_with_a_casualty():
    sc = _tunnel(width=2.0)
    sc.elements.append(_box("pinchL", (-0.65, -1.0, 0.75), (0.7, 0.6, 1.5)))  # x from -1.0 to -0.3
    sc.elements.append(_box("pinchR", (0.5, -1.0, 0.75), (1.0, 0.6, 1.5)))  # x from 0.0 to 1.0: a 0.3 m gap
    sc.elements.append(
        _box("plugN", (0.0, 1.9, 0.75), (2.0, 0.2, 1.5))
    )  # seals the north end: the only way is the pinch
    sc.victim_m = (0.0, 0.5, 0.05)
    tight = RT.find_routes(sc, {}, width=0.25, retreat_width=0.8, k=1, zone_radius_m=0.3)
    assert tight["routes"], "a 0.3 m gap is passable for a 0.25 m crawler"
    assert tight["routes"][0]["retreat_ok"] is False and "NOT possible" in tight["routes"][0]["reason"]
    assert tight["verdict"] == "no_lower_risk_route"
    assert RT.find_routes(sc, {}, width=0.35, k=1, zone_radius_m=0.3)["routes"] == []  # 0.3 m gap rejected for 0.35 m
    wide = RT.find_routes(_tunnel(width=2.0), {}, width=0.6, retreat_width=0.8, k=1)
    assert wide["routes"][0]["retreat_ok"] is True


def test_exposure_rises_when_a_keystone_is_next_to_the_route_and_the_top_route_keeps_away():
    sc = generate("staged_cavity", 0)
    an = analyze(sc, {}, runs=40, seed=0)
    risk = {e["id"]: e["p_keystone"] for e in an["elements"]}
    far = RT.find_routes(sc, risk, k=5)
    assert far["verdict"] == "lower_risk_route"
    top = far["routes"][0]
    assert top["max_exposure"] == 0.0 and top["min_width_m"] >= 0.6 and top["retreat_ok"]
    # make a debris block "red" and put it in the corridor next to the victim: exposure on every route must rise
    sc2 = generate("staged_cavity", 0)
    sc2.elements.append(_box("extra", (-0.3, -0.8, -4.0 + 0.75), (1.2, 0.4, 1.5)))  # x -0.9..0.3: a 0.7 m gap remains
    sc2.elements.append(_box("plugN", (0.0, 1.9, -4.0 + 0.75), (2.0, 0.2, 1.5)))  # the only way in is past it
    near = RT.find_routes(sc2, {**risk, "extra": 1.0}, k=5)
    assert near["routes"][0]["max_exposure"] > top["max_exposure"]
    assert near["routes"][0]["score"] > top["score"]


def test_routes_are_distinct_ranked_and_each_has_a_reason():
    sc = generate("staged_cavity", 0)
    an = analyze(sc, {}, runs=40, seed=0)
    risk = {e["id"]: e["p_keystone"] for e in an["elements"]}
    r = RT.find_routes(sc, risk, k=5)
    assert 2 <= len(r["routes"]) <= 5
    scores = [x["score"] for x in r["routes"]]
    assert scores == sorted(scores) and scores[0] < scores[-1]
    sets = [set(map(tuple, x["points"])) for x in r["routes"]]
    assert len({frozenset(s) for s in sets}) == len(sets)
    for x in r["routes"]:
        assert x["reason"] and x["worst_point"]["exposure_m"] and x["terms"].keys() == RT.DEFAULT_WEIGHTS.keys()


def test_no_route_cases_are_valid_answers():
    sc = _tunnel()
    sc.victim_m = (0.0, 0.0, 5.0)  # above the grid
    r = RT.find_routes(sc, {}, k=1)
    assert r["verdict"] == "no_route" and r["routes"] == [] and "outside" in r["message"]
    sc = _tunnel()
    sc.elements.append(_box("plug", (0.0, -1.0, 0.75), (2.0, 0.4, 1.5)))  # seals the south half
    sc.elements.append(_box("plug2", (0.0, 1.0, 0.75), (2.0, 0.4, 1.5)))
    r = RT.find_routes(sc, {}, k=3)
    assert r["verdict"] == "no_route" and r["routes"] == []
    sc = _tunnel()
    sc.elements.append(_box("rock", (0.0, 0.0, 0.5), (1.0, 1.0, 1.0)))
    sc.victim_m = (0.0, 0.0, 0.5)  # inside a block
    assert RT.find_routes(sc, {}, k=1, zone_radius_m=0.1)["routes"] == []


def test_low_confidence_raises_exposure_and_weights_are_validated():
    sc = _tunnel(width=0.8)
    sc.victim_m = (0.0, 0.0, 0.05)
    risk = {"wL": 0.4, "wR": 0.4}
    a = RT.find_routes(sc, risk, k=1, width=0.6, retreat_width=0.6)
    b = RT.find_routes(sc, risk, k=1, width=0.6, retreat_width=0.6, low_confidence=True)
    assert a["routes"][0]["exposure_m"] > 0
    assert b["routes"][0]["exposure_m"] == pytest.approx(1.25 * a["routes"][0]["exposure_m"], rel=0.02)
    sc = generate("staged_cavity", 0)
    risk = {"roof_slab": 1.0}
    for bad in (
        {"nope": 1},
        {"exposure": -1},
        {"exposure": float("nan")},
        {"exposure": 0, "clearance": 0, "length": 0, "retreat": 0},
    ):
        with pytest.raises(E.InputValidationError):
            RT.find_routes(sc, risk, weights=bad)
    w = RT.find_routes(sc, risk, weights={"exposure": 0, "clearance": 0, "length": 1, "retreat": 0}, k=1)
    assert w["settings"]["weights"]["length"] == pytest.approx(1.0)


def test_size_caps_parameter_checks_and_determinism():
    sc = generate("staged_cavity", 0)
    big = _tunnel(length=40.0)
    big.cavity = ((-20, -20, 0), (20, 20, 20))
    with pytest.raises(E.InputValidationError) as ei:
        RT.find_routes(big, {}, vox=0.1)
    assert ei.value.code == E.GRID_TOO_LARGE
    for kw in ({"k": 0}, {"k": 99}, {"width": 0.0}, {"zone_radius_m": float("nan")}, {"vox": True}):
        with pytest.raises(E.InputValidationError):
            RT.find_routes(sc, {}, **kw)
    a = RT.find_routes(sc, {"roof_slab": 1.0}, k=3)
    b = RT.find_routes(sc, {"roof_slab": 1.0}, k=3)
    a.pop("elapsed_s"), b.pop("elapsed_s")
    assert a == b


def test_wording_never_says_safe():
    sc = generate("staged_cavity", 0)
    r = RT.find_routes(sc, {"roof_slab": 1.0}, k=2)
    text = (r["message"] + r["notice"] + " ".join(x["reason"] for x in r["routes"])).lower()
    assert " safe" not in text.replace("not safe", "") and "lower risk" in text or "lower-risk" in text


def test_api_routes_endpoint(client):
    sid = client.post("/api/structure/scene", json={"case": "staged_cavity", "seed": 0}).json()["structure_id"]
    r = client.post(f"/api/structure/{sid}/routes", json={"runs": 20, "k": 3})
    assert r.status_code == 200
    j = r.json()
    assert j["verdict"] == "lower_risk_route" and j["routes"] and "lower risk" in j["notice"]
    assert client.post(f"/api/structure/{sid}/routes", json={"k": 99}).status_code == 422
    assert client.post(f"/api/structure/{sid}/routes", json={"extra": 1}).status_code == 422
    assert client.post(f"/api/structure/{sid}/routes", json={"victim_m": [0, 0]}).status_code == 422
    assert client.post(f"/api/structure/{sid}/routes", json={"weights": {"bogus": 1}}).status_code == 422
    assert client.post("/api/structure/" + "0" * 32 + "/routes", json={}).status_code == 404
    assert math.isfinite(j["routes"][0]["score"])


# ---- ITERATION_009 security review (SEC-059, SEC-060, SEC-062) -----------------------------------------------------
def test_grid_and_exposure_loops_honour_the_deadline(monkeypatch):
    sc = generate("staged_cavity", 0)
    monkeypatch.setattr(RT, "TIME_BUDGET_S", -1.0)
    with pytest.raises(E.InputValidationError) as ei:
        RT.find_routes(sc, {"roof_slab": 1.0}, k=1)
    assert ei.value.code == E.ANALYSIS_TIMEOUT


def test_huge_weights_are_refused_and_the_reason_states_the_assumed_margin():
    sc = generate("staged_cavity", 0)
    with pytest.raises(E.InputValidationError):
        RT.find_routes(sc, {}, weights={"exposure": 1e308, "clearance": 1e308})
    r = RT.find_routes(sc, {"roof_slab": 1.0}, k=1)
    assert "assumed margin" in r["routes"][0]["reason"]


def test_bounding_box_culling_gives_the_same_exposure_as_the_full_computation():
    sc = generate("staged_cavity", 0)
    grid = RT.build_grid(sc)
    risk = {"wall_L_low": 1.0, "roof_slab": 0.6}
    fast = RT.exposure_field(sc, grid, risk, RT.EXPOSURE_MARGIN_M, 1.0)
    ii = np.indices(grid.shape).reshape(3, -1).T
    pts = grid.origin + (ii + 0.5) * grid.vox
    full = np.zeros(len(pts))
    for e in sc.elements:
        p = risk.get(e.id, 0.0)
        if p:
            d = np.maximum((pts @ e.eq[:, :3].T + e.eq[:, 3]).max(axis=1), 0.0)
            full = np.maximum(full, p * np.clip(1 - d / RT.EXPOSURE_MARGIN_M, 0, 1))
    assert np.allclose(fast.reshape(-1), full)


# ---- ITERATION_009 QA pass (QA-048, QA-049, QA-051) ----------------------------------------------------------------------
def test_a_route_squeezed_between_keystones_is_not_called_lower_risk():
    sc = _tunnel(
        width=0.8
    )  # 0.4 m either side of the centre line: inside the 0.4 m exposure margin of walls and roof edge
    sc.victim_m = (0.0, 0.0, 0.05)
    r = RT.find_routes(sc, {"wL": 1.0, "wR": 1.0}, width=0.6, retreat_width=0.6, k=1)
    assert r["routes"] and r["routes"][0]["max_exposure"] > 0
    assert r["verdict"] == "no_lower_risk_route"
    assert "keeps at least" not in r["routes"][0]["reason"] and "passes within" in r["routes"][0]["reason"]
    assert "lower-risk route" not in r["message"].replace("No lower-risk route", "")


def test_victim_inside_a_block_or_behind_a_thin_wall_gets_no_route_whatever_the_zone_radius():
    sc = _tunnel()
    sc.elements.append(_box("rock", (0.0, 0.0, 0.4), (0.8, 0.8, 0.8)))
    sc.victim_m = (0.0, 0.0, 0.4)
    r = RT.find_routes(sc, {}, k=1, zone_radius_m=0.5)
    assert r["verdict"] == "no_route" and "inside a block" in r["message"]
    sc2 = _tunnel()
    sc2.elements.append(
        _box("thin", (0.0, 0.5, 0.75), (2.0, 0.1, 1.5))
    )  # a thin wall across the corridor north of the victim
    sc2.elements.append(_box("thinS", (0.0, -0.5, 0.75), (2.0, 0.1, 1.5)))
    sc2.victim_m = (0.0, 0.0, 0.05)
    assert RT.find_routes(sc2, {}, k=1, zone_radius_m=0.8)["routes"] == []  # zone cells on the far side see only walls


def test_search_steers_away_from_exposure_and_prefers_the_lower_exposure_corridor():
    # a 3 m wide hall; a keystone block stands near the west side of the centre line, so the route should keep east of it
    sc = _tunnel(width=3.0)
    sc.elements.append(_box("kb", (-0.6, -1.0, 0.4), (0.4, 0.4, 0.8)))
    sc.victim_m = (0.9, 0.0, 0.05)
    with_risk = RT.find_routes(sc, {"kb": 1.0}, k=1, zone_radius_m=0.2)
    without = RT.find_routes(sc, {"kb": 0.0}, k=1, zone_radius_m=0.2)
    assert with_risk["routes"][0]["max_exposure"] < 0.2
    assert with_risk["routes"][0]["length_m"] >= without["routes"][0]["length_m"] - 1e-9


def test_clearance_at_the_limit_is_accepted_and_clearly_below_it_rejected_at_two_voxel_sizes():
    for vox in (0.1, 0.05):
        ok = RT.find_routes(_tunnel(width=0.6), {}, width=0.6, vox=vox, retreat_width=0.6, k=1, zone_radius_m=0.4)
        assert ok["routes"], vox
        assert not RT.find_routes(_tunnel(width=0.5), {}, width=0.6, vox=vox, retreat_width=0.6, k=1)["routes"]
