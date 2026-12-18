"""ITERATION_011: beam model against closed forms, Factor of Safety, prop search. Simulated scenes only."""

import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from subsurface import errors as E
from subsurface.api.app import app
from subsurface.structure import shoring as SH
from subsurface.structure.generator import generate
from subsurface.structure.scene import Element, Scene, box_vertices

E_C, B, D, L = 30e9, 0.3, 0.5, 4.0
A, IY, IZ = B * D, B * D**3 / 12, D * B**3 / 12


def _ss(qz=0.0, qy=0.0, pts=None, n=40, sup=((0.0, "pin"), (L, "pin"))):
    xs = np.linspace(0, L, n + 1)
    return SH.solve_beam(xs, E_C, A, IY, IZ, list(sup), [qz] * n, [qy] * n, pts)


def test_simply_supported_udl_matches_closed_form():
    w = 10000.0
    r = _ss(qz=w)
    assert np.abs(r["defl"]).max() == pytest.approx(5 * w * L**4 / (384 * E_C * IY), rel=1e-6)
    assert r["my"].max() == pytest.approx(w * L**2 / 8, rel=1e-6)
    assert r["vz"].max() == pytest.approx(w * L / 2, rel=1e-6)
    assert sum(r["react"].values()) == pytest.approx(w * L, rel=1e-9)


def test_simply_supported_midspan_point_load_matches_closed_form():
    p = 5000.0
    r = _ss(pts=[(L / 2, p, 0.0)])
    assert np.abs(r["defl"]).max() == pytest.approx(p * L**3 / (48 * E_C * IY), rel=1e-6)
    assert r["my"].max() == pytest.approx(p * L / 4, rel=1e-6)


def test_cantilever_tip_load_matches_closed_form():
    p = 5000.0
    r = _ss(pts=[(L, p, 0.0)], sup=((0.0, "fixed"),))
    assert np.abs(r["defl"]).max() == pytest.approx(p * L**3 / (3 * E_C * IY), rel=1e-6)
    assert r["my"].max() == pytest.approx(p * L, rel=1e-6)
    assert r["react"][0.0] == pytest.approx(p, rel=1e-9)


def test_lateral_load_uses_the_weak_axis_stiffness():
    w = 10000.0
    r = _ss(qy=w)
    assert r["mz"].max() == pytest.approx(w * L**2 / 8, rel=1e-6)
    assert r["my"].max() < 1e-3 * r["mz"].max()


def test_prop_reaction_of_a_two_span_beam_matches_three_moment_result():
    w = 10000.0
    r = _ss(qz=w, sup=((0.0, "pin"), (L / 2, "prop"), (L, "pin")))
    assert r["react"][L / 2] == pytest.approx(1.25 * w * L / 2, rel=1e-6)  # 5/8 wL for each span pair = 1.25 w (L/2)


def test_prop_euler_load_matches_the_formula():
    h = 2.5
    od, t = SH.PROP["od_m"], SH.PROP["wall_m"]
    inertia = math.pi / 64 * (od**4 - (od - 2 * t) ** 4)
    assert SH.prop_capacity(h)["euler_n"] == pytest.approx(math.pi**2 * SH.PROP["E"] * inertia / h**2, rel=1e-12)
    assert SH.prop_capacity(h)["capacity_n"] == pytest.approx(
        SH.PROP["knockdown"] * min(SH.prop_capacity(h)["euler_n"], SH.prop_capacity(h)["yield_n"])
    )
    assert SH.prop_capacity(1.0)["capacity_n"] >= SH.prop_capacity(3.0)["capacity_n"]


def _span_scene(material="masonry", length=5.0, depth=0.25, width=1.0, debris_kg=0.0, h=1.5):
    els = [
        Element.build("wL", "block", "concrete", box_vertices((-length / 2 + 0.25, 0, h / 2), (0.5, width, h))),
        Element.build("wR", "block", "concrete", box_vertices((length / 2 - 0.25, 0, h / 2), (0.5, width, h))),
        Element.build("span", "slab", material, box_vertices((0, 0, h + depth / 2), (length, width, depth))),
    ]
    if debris_kg:
        side = (debris_kg / 2400.0) ** (1 / 3)
        els.append(
            Element.build("debris", "block", "concrete", box_vertices((0, 0, h + depth + side / 2), (side, side, side)))
        )
    sc = Scene("span", 0.0, els)
    return sc


def test_hand_calculation_of_the_unshored_factor_of_safety():
    sc = _span_scene()
    r = SH.shore(sc, "span", {}, rescuer_kg=200.0, aftershock_frac=0.0, max_props=0)
    # supports are at the wall centres (x = +-2.25): a 4.5 m span with 0.25 m overhangs; midspan rescuer governs
    Ls, b, d = 4.5, 1.0, 0.25
    q = 1900 * 9.81 * b * d
    m = q * Ls**2 / 8 + 200 * 9.81 * Ls / 4
    m_cap = 0.5e6 * b * d * d / 6
    # the overhangs hog slightly (reducing midspan moment), so the model FoS is at least the simple-span hand value
    assert r["before"]["fos"] >= m_cap / m * 0.999
    assert r["before"]["fos"] == pytest.approx(m_cap / m, rel=0.08)
    assert r["before"]["governing"] == "bending"


def test_a_weak_span_is_shored_and_the_factor_of_safety_rises_to_the_target():
    sc = _span_scene()
    r = SH.shore(sc, "span", {}, max_props=6)
    assert r["before"]["fos"] < 1.0 and r["reached_target"] is True
    assert r["after"]["fos"] >= 2.0 and 1 <= len(r["props"]) <= 6
    fos = [h["fos"] for h in r["search"]]
    assert fos == sorted(fos)  # every added prop line raised the governing Factor of Safety
    assert all(p["load_n"] > 0 for p in r["props"])
    assert "reached on this model" in r["summary"]


def test_adding_props_never_lowers_the_bending_and_shear_factors_on_a_simple_span():
    beam = SH.beam_from_element(_span_scene(), "span")
    last = (0.0, 0.0)
    for props in ([], [2.5], [1.5, 3.5], [1.0, 2.5, 4.0]):
        ev = SH.evaluate(beam, 1.0, props)
        cur = (ev["checks"]["bending"], ev["checks"]["shear"])
        assert cur[0] >= last[0] - 1e-9 and cur[1] >= last[1] - 1e-9
        last = cur


def test_a_span_that_cannot_reach_the_target_says_so():
    sc = _span_scene(length=6.0, depth=0.1, debris_kg=3000)
    r = SH.shore(sc, "span", {}, max_props=1)
    assert r["reached_target"] is False and r["after"]["fos"] < 2.0
    assert "NOT reached" in r["summary"] and "engineer" in r["summary"]


def test_the_200_kg_rescuer_changes_the_demand_by_the_expected_amount():
    beam = SH.beam_from_element(_span_scene(), "span")
    no = SH.evaluate(beam, 1.0, [], rescuer_kg=0.0, aftershock=0.0)
    yes = SH.evaluate(beam, 1.0, [], rescuer_kg=200.0, aftershock=0.0)
    q = beam["density"] * 9.81 * beam["width_m"] * beam["depth_m"]
    ls = 4.5
    ratio = (q * ls**2 / 8 + 200 * 9.81 * ls / 4) / (q * ls**2 / 8)
    assert no["fos"] / yes["fos"] == pytest.approx(ratio, rel=0.1)
    assert no["fos"] > yes["fos"]


def test_damage_and_aftershock_lower_the_factor_and_strength_range_brackets_it():
    sc = _span_scene(material="reinforced_concrete", depth=0.15, length=6.0)
    clean = SH.shore(sc, "span", {}, max_props=0)["before"]
    rec = {"value": 6.0, "source": "manual", "confidence": 1.0}
    dmg = SH.shore(sc, "span", {"crack_width_mm": rec, "exposed_rebar": {**rec, "value": True}}, max_props=0)
    assert dmg["settings"]["strength_factor"] == pytest.approx(0.70 * 0.80)
    assert dmg["before"]["fos"] < clean["fos"]
    assert SH.shore(sc, "span", {}, aftershock_frac=0.3, max_props=0)["before"]["fos"] < clean["fos"]
    rg = clean["range"]
    assert rg["low"] < clean["fos"] < rg["high"] or clean["checks"]["prop"] is not None


def test_strength_factor_is_floored_and_only_lowers():
    rec = lambda v: {"value": v, "source": "manual", "confidence": 1.0}  # noqa: E731
    f, used = SH.strength_factor(
        {
            "heat_fire": rec("burned"),
            "crack_width_mm": rec(9),
            "exposed_rebar": rec(True),
            "corrosion": rec("heavy"),
            "spalling": rec("severe"),
        }
    )
    assert f == SH.MIN_FACTOR and len(used) == 5
    assert SH.strength_factor({})[0] == 1.0


def test_inputs_are_checked_and_unsuitable_elements_refused():
    sc = _span_scene()
    for kw in (
        {"rescuer_kg": -1},
        {"rescuer_kg": float("nan")},
        {"aftershock_frac": 0.9},
        {"target": 0.5},
        {"max_props": 99},
        {"max_props": True},
    ):
        with pytest.raises(E.InputValidationError):
            SH.shore(sc, "span", {}, **kw)
    with pytest.raises(E.InputValidationError):
        SH.shore(sc, "nope", {})
    with pytest.raises(E.InputValidationError):
        SH.shore(sc, "wL", {})  # rests on the ground
    with pytest.raises(E.InputValidationError):
        SH.shore(generate("lean_to_slab", 0), "slab", {})  # tilted, not box-like


def test_staged_cavity_roof_reports_a_measured_factor_with_the_governing_check():
    r = SH.shore(generate("staged_cavity", 0), "roof_slab", {})
    assert r["before"]["governing"] in {"bending", "shear"} and math.isfinite(r["before"]["fos"])
    assert r["reached_target"] is (r["after"]["fos"] >= 2.0)
    assert "not reviewed by a civil engineer" in r["notice"] and r["settings"]["review_status"] == "unreviewed"


def test_determinism_and_wording():
    sc = _span_scene()
    a, b = SH.shore(sc, "span", {}), SH.shore(sc, "span", {})
    a.pop("elapsed_s"), b.pop("elapsed_s")
    assert a == b
    import re

    assert not re.search(r"\bsafe\b", (a["summary"] + a["notice"]).lower().replace("not safe", ""))


def test_time_budget_is_enforced(monkeypatch):
    monkeypatch.setattr(SH, "TIME_BUDGET_S", -1.0)
    with pytest.raises(E.InputValidationError) as ei:
        SH.shore(_span_scene(), "span", {})
    assert ei.value.code == E.ANALYSIS_TIMEOUT


@pytest.fixture()
def client():
    return TestClient(app, base_url="http://127.0.0.1:8765", headers={"host": "127.0.0.1:8765"})


def test_api_shore(client):
    sid = client.post("/api/structure/scene", json={"case": "staged_cavity", "seed": 0}).json()["structure_id"]
    r = client.post(f"/api/structure/{sid}/shore", json={"element_id": "roof_slab"})
    assert r.status_code == 200 and r.json()["before"]["fos"] > 0 and r.json()["element_id"] == "roof_slab"
    for bad in (
        {"element_id": "a b"},
        {"element_id": "roof_slab", "extra": 1},
        {"element_id": "roof_slab", "max_props": 99},
        {"element_id": "roof_slab", "rescuer_kg": -5},
        {"element_id": "roof_slab", "target_fos": 9},
    ):
        assert client.post(f"/api/structure/{sid}/shore", json=bad).status_code == 422
    assert client.post(f"/api/structure/{sid}/shore", json={"element_id": "wall_L_low"}).status_code == 422
    assert client.post("/api/structure/" + "0" * 32 + "/shore", json={"element_id": "x"}).status_code == 404
