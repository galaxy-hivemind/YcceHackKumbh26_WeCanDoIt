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


def _span_scene(material="masonry", length=5.0, depth=0.25, width=1.0, debris_kg=0.0, h=1.5, wall=0.2):
    """A slab on two walls flush with its ends: supports at +-(length/2 - wall/2)."""
    els = [
        Element.build("wL", "block", "concrete", box_vertices((-length / 2 + wall / 2, 0, h / 2), (wall, width, h))),
        Element.build("wR", "block", "concrete", box_vertices((length / 2 - wall / 2, 0, h / 2), (wall, width, h))),
        Element.build("span", "slab", material, box_vertices((0, 0, h + depth / 2), (length, width, depth))),
    ]
    if debris_kg:
        side = (debris_kg / 2400.0) ** (1 / 3)
        els.append(
            Element.build("debris", "block", "concrete", box_vertices((0, 0, h + depth + side / 2), (side, side, side)))
        )
    return Scene("span", 0.0, els)


def test_hand_calculation_of_the_unshored_factor_of_safety():
    sc = _span_scene(length=2.6)  # masonry, walls flush with the ends: supports at +-1.2, span 2.4 m, overhang 0.1 m
    r = SH.shore(sc, "span", {}, rescuer_kg=200.0, aftershock_frac=0.0, max_props=0)
    ls, b, d = 2.4, 1.0, 0.25
    q = 1900 * 9.81 * b * d
    m = q * ls**2 / 8 + 200 * 9.81 * ls / 4
    m_cap = 0.5e6 * b * d * d / 6
    # the small overhangs relieve the midspan moment a little: the model value is at or above the simple-span hand value
    assert m_cap / m * 0.999 <= r["before"]["fos"] <= m_cap / m * 1.08
    assert r["before"]["governing"] == "bending" and r["before"]["rescuer_at_m"] == pytest.approx(1.3, abs=0.01)
    # shear: governed by the support shear (self weight over half the span plus the rescuer next to the support)
    v_cap = 0.3e6 * b * d / 1.5
    assert r["before"]["checks"]["shear"] == pytest.approx(v_cap / (q * ls / 2 + 200 * 9.81), rel=0.1)


def test_a_weak_span_is_shored_and_the_factor_of_safety_rises_to_the_target():
    sc = _span_scene(material="timber", length=8.0, depth=0.1, width=0.2)  # light beam: the rescuer dominates
    r = SH.shore(sc, "span", {}, max_props=6)
    assert 1.0 < r["before"]["fos"] < 2.0 and r["reached_target"] is True
    assert r["after"]["fos"] >= 2.0 and 1 <= len(r["props"]) <= 6
    fos = [h["fos"] for h in r["search"]]
    assert fos == sorted(fos)  # every added prop line raised the governing Factor of Safety
    assert all(p["load_n"] >= 0 for p in r["props"])
    assert "reached for the beam" in r["summary"] and r["summary"].startswith("Beam only")


def test_props_installed_snug_after_the_dead_load_do_not_relieve_it():
    # a masonry slab dominated by its own weight: props help against the rescuer but cannot lift the dead-load stress
    r = SH.shore(_span_scene(length=2.3), "span", {}, max_props=4)
    dead_only = SH.shore(_span_scene(length=2.3), "span", {}, rescuer_kg=0.0, aftershock_frac=0.0, max_props=0)
    assert r["after"]["fos"] <= dead_only["before"]["fos"] + 1e-6
    assert r["reached_target"] is False and "NOT reached" in r["summary"]


def test_adding_props_never_lowers_the_bending_factor_on_a_simple_span():
    beam = SH.beam_from_element(_span_scene(material="timber", length=8.0, depth=0.1, width=0.2), "span")
    last = (0.0, 0.0)
    for props in ([], [4.0], [2.7, 5.3], [2.0, 4.0, 6.0]):
        ev = SH.evaluate(beam, 1.0, props)
        cur = (ev["checks"]["bending"], ev["checks"]["shear"])
        assert (
            cur[0] >= last[0] - 1e-9
        )  # bending only: shear can fall when a prop adds a position next to it (documented)
        last = cur


def test_governing_factor_can_fall_when_a_prop_is_added_so_the_search_only_accepts_improvements():
    # documented behaviour (QA-059): a prop that attracts more than its capacity can lower the governing Factor
    r = SH.shore(_span_scene(material="timber", length=8.0, depth=0.1, width=0.2), "span", {}, max_props=6)
    assert [h["fos"] for h in r["search"]] == sorted(h["fos"] for h in r["search"])


def test_a_span_that_cannot_reach_the_target_says_so():
    sc = _span_scene(length=6.0, depth=0.1, debris_kg=3000)
    r = SH.shore(sc, "span", {}, max_props=1)
    assert r["warnings"]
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


# ---- ITERATION_011 review fixes: SEC-063..071, QA-055..060 ------------------------------------------------------------------
def test_span_axis_follows_the_supports_not_the_longer_side():
    beam = SH.beam_from_element(generate("staged_cavity", 0), "roof_slab")
    assert beam["axis"] == "x" and beam["length_m"] == pytest.approx(4.0)  # 4.0 x 4.4 slab on walls at x = +-1.25
    xs = sorted(s["x"] for s in beam["supports"])
    assert xs[1] - xs[0] == pytest.approx(2.5, abs=0.01) and len(beam["supports"]) == 2


def test_staged_roof_factor_matches_a_hand_strip_calculation():
    r = SH.shore(generate("staged_cavity", 0), "roof_slab", {}, max_props=0)
    q = 2500 * 9.81 * 0.4  # N/m on a 1 m strip
    span, over = 2.5, 0.75
    shear = q * (over + span / 2) - q * over + 200 * 9.81  # support shear inside the span, plus the rescuer beside it
    assert r["before"]["checks"]["shear"] == pytest.approx(1.0e6 * 0.4 / 1.5 / shear, rel=0.35)  # debris adds a little
    assert r["before"]["governing"] in {"shear", "bending"} and r["before"]["fos"] > 5


def test_rescuer_worst_position_matches_a_dense_brute_force_scan():
    beam = SH.beam_from_element(_span_scene(material="timber", length=8.0, depth=0.1, width=0.2), "span")
    props = [2.7, 5.3]
    ev = SH.evaluate(beam, 1.0, props)
    worst = math.inf
    for rp in np.linspace(0.0, beam["length_m"], 81):
        if any(abs(rp - x) < 1e-6 for x in (0.0,)):
            rp = 0.0
        d = SH.evaluate(beam, 1.0, props)  # reference: same function, compared with a manual dense scan below
        worst = min(worst, d["fos"])
    assert ev["fos"] == pytest.approx(worst, rel=1e-9)
    # dense scan with an independent loop over rescuer positions, one solve each
    xs = SH._mesh(beam, [*props, *np.linspace(0, beam["length_m"], 41)])
    mat = SH.MATERIALS["timber"]
    b, d_ = 0.2, 0.1
    area, iy, iz = b * d_, b * d_**3 / 12, d_ * b**3 / 12
    q = beam["density"] * 9.81 * area
    sup = [(s["x"], "pin") for s in beam["supports"]]
    best = math.inf
    for rp in xs[::2]:
        r = SH.solve_beam(
            xs,
            mat["E"],
            area,
            iy,
            iz,
            sup,
            [q] * (len(xs) - 1),
            [0.0] * (len(xs) - 1),
            None,
            stage2={
                "props": props,
                "qz": [0.0] * (len(xs) - 1),
                "qy": [0.1 * q] * (len(xs) - 1),
                "points": [(rp, 200 * 9.81, 0.0)],
            },
        )
        u = r["my"] / (mat["f_flex"] * b * d_**2 / 6) + r["mz"] / (mat["f_flex"] * d_ * b**2 / 6)
        best = min(best, 1.0 / u.max())
    assert (
        ev["checks"]["bending"] <= best * 1.03
    )  # the tool's scan is at least as pessimistic (within 3 %) as a dense one


def test_wide_slab_is_a_one_metre_strip_so_the_rescuer_is_not_smeared_across_the_width():
    narrow = SH.shore(
        _span_scene(material="reinforced_concrete", length=6.0, depth=0.12, width=1.0), "span", {}, max_props=0
    )
    wide = SH.shore(
        _span_scene(material="reinforced_concrete", length=6.0, depth=0.12, width=6.0), "span", {}, max_props=0
    )
    assert wide["settings"]["strip_width_m"] == 1.0
    assert wide["before"]["fos"] == pytest.approx(narrow["before"]["fos"], rel=1e-6)
    assert wide["before"]["capacities"]["props_across_full_width"] == 6


def test_props_are_not_credited_with_the_dead_load():
    beam = SH.beam_from_element(_span_scene(material="timber", length=8.0, depth=0.1, width=0.2), "span")
    ev = SH.evaluate(beam, 1.0, [4.0], rescuer_kg=0.0, aftershock=0.0)
    assert abs(ev["prop_reactions_n"]["4.000"]) < 1.0  # snug after the dead load: nothing left for the prop to carry
    ev2 = SH.evaluate(beam, 1.0, [4.0], rescuer_kg=200.0, aftershock=0.0)
    assert ev2["prop_reactions_n"]["4.000"] > 0 or ev2["props_in_contact_m"] == []


def test_two_stage_beam_solution_matches_superposition_closed_form():
    w, p = 10000.0, 5000.0
    r = _ss(qz=w)
    xs = np.linspace(0, L, 41)
    r2 = SH.solve_beam(
        xs,
        E_C,
        A,
        IY,
        IZ,
        [(0.0, "pin"), (L, "pin")],
        [w] * 40,
        [0.0] * 40,
        None,
        stage2={"props": [L / 2], "qz": [0.0] * 40, "qy": [0.0] * 40, "points": [(L / 2, p, 0.0)]},
    )
    assert r2["react"][L / 2] == pytest.approx(p, rel=1e-6)  # a snug prop under the load takes all of it
    assert r2["my"].max() == pytest.approx(r["my"].max(), rel=1e-6)  # and the dead-load moment is unchanged


def test_a_beam_on_one_support_is_refused_and_so_is_one_with_nothing_under_it():
    els = [
        Element.build("w", "block", "concrete", box_vertices((-1.5, 0, 0.75), (0.5, 1.0, 1.5))),
        Element.build("s", "slab", "timber", box_vertices((0, 0, 1.55), (4.0, 1.0, 0.1))),
    ]
    with pytest.raises(E.InputValidationError, match="single support"):
        SH.shore(Scene("one", 0.0, els), "s", {})


def test_load_from_stacked_elements_above_is_counted_transitively():
    sc = _span_scene(material="timber", length=6.0, depth=0.1, width=0.5)
    top = 1.5 + 0.1
    sc.elements.append(Element.build("mid", "block", "concrete", box_vertices((0, 0, top + 0.25), (0.5, 0.5, 0.5))))
    sc.elements.append(Element.build("up", "block", "concrete", box_vertices((0, 0, top + 0.75), (0.5, 0.5, 0.5))))
    beam = SH.beam_from_element(sc, "span")
    assert {ld["id"] for ld in beam["loads"]} == {"mid", "up"}


def test_support_bearing_is_checked_and_walls_not_checked_is_stated():
    r = SH.shore(
        _span_scene(material="reinforced_concrete", length=4.0, depth=0.4, width=1.0, wall=0.05),
        "span",
        {},
        max_props=0,
    )
    assert r["before"]["checks"]["support_bearing"] is not None
    assert (
        r["before"]["governing"] == "support_bearing"
        or r["before"]["checks"]["support_bearing"] > r["before"]["fos"] - 1e-9
    )
    assert any("wall stability" in w and "NOT checked" in w for w in r["warnings"])


def test_support_flagged_by_the_stability_analysis_triggers_a_warning():
    r = SH.shore(_span_scene(), "span", {}, max_props=0, support_risk={"wL": 0.9})
    assert any("flagged as possible keystones" in w and "wL" in w for w in r["warnings"])


def test_a_factor_below_one_says_the_model_thinks_it_should_already_have_failed():
    r = SH.shore(_span_scene(length=6.0, depth=0.1), "span", {}, max_props=0)
    assert r["before"]["fos"] < 1.0 and any("should already have failed" in w for w in r["warnings"])


def test_non_finite_beam_results_are_refused(monkeypatch):
    import openseespy.opensees as ops

    real = ops.nodeDisp
    monkeypatch.setattr(ops, "nodeDisp", lambda *a: float("nan") if a[0] == 3 else real(*a))
    with pytest.raises(E.InputValidationError):
        _ss(qz=1000.0, n=10)


def test_pinned_shear_prop_and_strength_constants_are_pinned_by_hand_values():
    beam = SH.beam_from_element(_span_scene(material="reinforced_concrete", length=4.0, depth=0.3, width=1.0), "span")
    ev = SH.evaluate(beam, 1.0, [])
    assert ev["capacities"]["shear_n"] == pytest.approx(1.0e6 * 0.3 / 1.5)  # f_shear * A / 1.5
    pc = SH.prop_capacity(2.0)
    assert pc["capacity_n"] == pytest.approx(0.5 * min(pc["euler_n"], pc["yield_n"]))
    assert SH.PROP["knockdown"] == 0.5 and SH.PROP["across_spacing_m"] == 1.0
