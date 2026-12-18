"""ITERATION_008: removal analysis, keystone map, ranking, damage model."""

import numpy as np
import pytest

from subsurface import errors as E
from subsurface.structure import damage
from subsurface.structure.generator import generate
from subsurface.structure.removal import MU_GRID, Analyzer, analyze, movement_potential, whatif
from subsurface.structure.scene import Element, Scene, box_vertices


def _blk(eid, c, s):
    return Element.build(eid, "block", "concrete", box_vertices(c, s))


def _rec(value, source="manual", conf=1.0):
    return {"value": value, "unit": None, "source": source, "confidence": conf, "updated_by": "t", "updated_at": "t"}


def _strip(r):
    r = dict(r)
    r.pop("elapsed_s")
    return r


# ---- keystones against the generator's designated truth (best case: scenes and solver share simplifications) -----------
def test_keystones_match_designated_truth_on_generated_scenes():
    tp = fp = fn = tn = 0
    n_scenes = 0
    for case, seeds in (
        ("arch_with_keystone", (0, 1)),
        ("lintel_on_two_columns", (0, 1)),
        ("lean_to_slab", (0, 1)),
        ("staged_cavity", (0, 1)),
        ("pancake_stack", (0,)),
    ):
        for seed in seeds:
            sc = generate(case, seed)
            r = analyze(sc, {}, runs=30, seed=seed)
            crit = set(sc.truth["critical"])
            n_scenes += 1
            for e in r["elements"]:
                red, c = e["status"] == "red", e["id"] in crit
                tp += red and c
                fp += red and not c
                fn += (not red) and c
                tn += (not red) and not c
    assert n_scenes == 9 and tp + fp + fn + tn == 70  # n reported with the F1
    prec, rec = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    f1 = 2 * prec * rec / max(prec + rec, 1e-9)
    assert (fp, fn) == (0, 0), f"disagreements: fp={fp} fn={fn} f1={f1:.3f}"
    assert f1 == pytest.approx(1.0)


def test_crown_of_the_arch_is_red_and_the_loose_block_is_the_safest_first_removal():
    sc = generate("arch_with_keystone", 3)
    r = analyze(sc, {}, runs=40, seed=1)
    by = {e["id"]: e for e in r["elements"]}
    assert by[sc.truth["keystone_of_interest"]]["status"] == "red"
    assert by["loose_block"]["status"] == "green" and by["loose_block"]["rank"] == 1
    assert by[sc.truth["keystone_of_interest"]]["fallen"]  # removal drops other voussoirs


def test_pancake_ranking_prefers_removing_what_drops_less_mass():
    r = analyze(generate("pancake_stack", 0), {}, runs=30, seed=2)
    by = {e["id"]: e for e in r["elements"]}
    assert by["slab2"]["fallen_mass_kg"] < by["slab1"]["fallen_mass_kg"] < by["slab0"]["fallen_mass_kg"]
    assert by["slab2"]["rank"] < by["slab1"]["rank"] < by["slab0"]["rank"]
    assert by["slab3"]["status"] == "green" and by["sp1_0"]["status"] == "green"


# ---- the 5 cm rule and the movement bound ------------------------------------------------------------------------------
@pytest.mark.parametrize("gap,expected", [(0.03, False), (0.04, False), (0.06, True), (0.08, True)])
def test_five_centimetre_rule_on_a_block_that_drops_a_known_distance(gap, expected):
    sc = Scene("t", 0.0, [_blk("spacer", (0, 0, gap / 2), (1, 1, gap)), _blk("top", (0, 0, gap + 0.5), (1, 1, 1))])
    out = Analyzer(sc).removal(0, 0.6)
    assert out.fallen == ["top"]
    assert out.movement_potential_m == pytest.approx(gap)
    assert out.keystone is expected


def test_movement_potential_is_unknown_when_the_falling_block_rests_on_something():
    sc = generate("lintel_on_two_columns", 0)
    ids = [e.id for e in sc.elements]
    # lintel loses a column but still touches the other one: it would tip or slide first, not drop freely
    assert movement_potential(sc, {ids.index("lintel")}, {ids.index("col_left")}) is None


def test_movement_potential_free_drop_distance():
    sc = Scene(
        "t", 0.0, [_blk("a", (0, 0, 0.5), (1, 1, 1)), _blk("b", (0, 0, 3.0), (1, 1, 1))]
    )  # b hovers 1.5 m above a
    assert movement_potential(sc, {1}, set()) == pytest.approx(1.5)
    assert movement_potential(sc, {1}, {0}) == pytest.approx(2.5)  # without a: drop to the ground


# ---- damage model and uncertainty -----------------------------------------------------------------------------------------
def test_damage_factors_never_exceed_one_and_the_table_is_marked_unreviewed():
    assert damage.REVIEW_STATUS == "unreviewed"
    assert all(0 < r["factor"] <= 1 and r["why"] for r in damage.DAMAGE_TABLE)


def test_more_damage_never_raises_friction_for_the_same_seed():
    base = damage.sample_mu({}, 200, 5)
    for fields in (
        {"wetness": _rec("wet")},
        {"wetness": _rec("flooded")},
        {"wetness": _rec("flooded"), "heat_fire": _rec("burned"), "crack_width_mm": _rec(8.0)},
    ):
        mu = damage.sample_mu(fields, 200, 5)
        assert (mu <= base + 1e-12).all()
    assert (
        damage.sample_mu({"wetness": _rec("flooded")}, 200, 5) <= damage.sample_mu({"wetness": _rec("wet")}, 200, 5)
    ).all()


def test_lower_confidence_in_an_ai_value_never_raises_friction():
    hi = damage.sample_mu({"wetness": _rec("damp", "ai", 0.9)}, 300, 7)
    lo = damage.sample_mu({"wetness": _rec("damp", "ai", 0.3)}, 300, 7)
    assert (lo <= hi + 1e-12).all() and (lo < hi).any()
    assert (
        damage.sample_mu({"wetness": _rec("damp", "ai", 1.0)}, 300, 7)
        == damage.sample_mu({"wetness": _rec("damp")}, 300, 7)
    ).all()


def test_sample_mu_modes_and_range():
    none, worst, base = (
        damage.sample_mu({}, 100, 1, mode="none"),
        damage.sample_mu({}, 100, 1, mode="worst"),
        damage.sample_mu({}, 100, 1),
    )
    assert none.min() >= damage.MU_BASE_RANGE[0] and none.max() <= damage.MU_BASE_RANGE[1]
    assert (worst < none).all() and (base == none).all()
    assert damage.sample_mu({}, 100, 1, mu_scale=0.5) == pytest.approx(none * 0.5)


def test_damage_makes_the_arch_less_likely_to_stand_and_never_safer():
    sc = generate("arch_with_keystone", 3)
    clean = analyze(sc, {}, runs=40, seed=3)
    hurt = analyze(
        sc,
        {"wetness": _rec("flooded"), "connection_state": _rec("failed"), "heat_fire": _rec("burned")},
        runs=40,
        seed=3,
    )
    assert hurt["intact_stands_share"] <= clean["intact_stands_share"]
    assert hurt["intact_stands_share"] < 1.0
    cp = {e["id"]: e["p_keystone"] for e in clean["elements"]}
    hp = {e["id"]: e["p_keystone"] for e in hurt["elements"]}
    assert all(hp[k] >= cp[k] - 1e-9 for k in cp) or hurt["intact_stands_share"] < clean["intact_stands_share"]
    assert hurt["damage_applied"] and hurt["damage_table_status"] == "unreviewed"


def test_low_confidence_ai_inputs_are_flagged_and_never_lower_keystone_share():
    sc = generate("arch_with_keystone", 3)
    sure = analyze(sc, {"wetness": _rec("wet", "ai", 0.95)}, runs=40, seed=3)
    unsure = analyze(sc, {"wetness": _rec("wet", "ai", 0.2)}, runs=40, seed=3)
    assert unsure["low_confidence_inputs"] == ["wetness"] and sure["low_confidence_inputs"] == []
    sp = {e["id"]: e["p_keystone"] for e in sure["elements"]}
    up = {e["id"]: e["p_keystone"] for e in unsure["elements"]}
    assert all(up[k] >= sp[k] - 1e-9 for k in sp)


# ---- determinism, limits, validation ----------------------------------------------------------------------------------------
def test_same_seed_gives_identical_results():
    sc = generate("staged_cavity", 1)
    assert _strip(analyze(sc, {}, runs=30, seed=4)) == _strip(analyze(sc, {}, runs=30, seed=4))


@pytest.mark.parametrize("runs", [9, 1001, True, 3.5, "50"])
def test_runs_must_be_an_integer_from_10_to_1000(runs):
    with pytest.raises(E.InputValidationError) as ei:
        analyze(generate("lintel_on_two_columns", 0), {}, runs=runs)
    assert ei.value.code == E.BAD_PARAMETER


def test_analysis_refuses_more_than_sixty_elements():
    els = [_blk(f"b{i}", (i * 1.5, 0, 0.5), (1, 1, 1)) for i in range(61)]
    with pytest.raises(E.InputValidationError) as ei:
        analyze(Scene("big", 0.0, els), {}, runs=10)
    assert ei.value.code == E.SCENE_TOO_LARGE


def test_every_ranked_item_has_a_reason_and_numbers():
    r = analyze(generate("arch_with_keystone", 0), {}, runs=30, seed=0)
    assert [e["rank"] for e in r["ranking"]] == list(range(1, len(r["ranking"]) + 1))
    for e in r["ranking"]:
        assert e["reason"] and "%" in e["reason"]
        assert 0.0 <= e["p_keystone"] <= 1.0 and 0.0 <= e["margin_ratio"] <= 1.0 and e["fallen_mass_kg"] >= 0
    assert r["notice"].startswith("Screening estimate") and "not an engineering approval" in r["notice"].lower()
    assert "safe" not in r["notice"].lower().replace("safety statement", "")


def test_sensitivity_reports_shares_between_zero_and_one():
    r = analyze(generate("arch_with_keystone", 0), {}, runs=30, seed=0)
    s = r["sensitivity"]
    assert s["variants"] == 6 and len(s["top3_share"]) == 3
    assert all(0.0 <= v <= 1.0 for v in s["top3_share"].values())


def test_whatif_on_crown_collapses_and_on_loose_block_does_not():
    sc = generate("arch_with_keystone", 3)
    w = whatif(sc, sc.truth["keystone_of_interest"], 0.6)
    assert w["keystone"] and len(w["fallen"]) >= 3 and w["fallen_mass_kg"] > 0
    w2 = whatif(sc, "loose_block", 0.6)
    assert not w2["keystone"] and w2["fallen"] == [] and 0.9 <= w2["margin_ratio"] <= 1.0


def test_whatif_validation():
    sc = generate("lintel_on_two_columns", 0)
    for bad in (("nope", 0.6), ("lintel", 0.01), ("lintel", 2.0), ("lintel", True)):
        with pytest.raises(E.InputValidationError):
            whatif(sc, *bad)


def test_friction_grid_covers_the_sampled_range():
    assert MU_GRID[0] <= 0.1 and MU_GRID[-1] >= damage.MU_BASE_RANGE[1] and np.all(np.diff(MU_GRID) > 0)


# ---- mutation-driven additions (ranking weights, thresholds, damage rows, repair, margin ratio) -------------------------------
def test_status_thresholds_are_pinned_at_20_and_5_percent():
    from subsurface.structure import removal as R

    assert (R.RED_SHARE, R.AMBER_SHARE) == (0.20, 0.05)
    assert [R._status(p) for p in (0.0, 0.049, 0.05, 0.199, 0.20, 1.0)] == [
        "green",
        "green",
        "amber",
        "amber",
        "red",
        "red",
    ]


def test_risk_score_weights_and_dominance():
    from subsurface.structure import removal as R

    assert R.WEIGHTS == {"p_keystone": 1.0, "fallen_mass": 0.5, "margin_loss": 0.3, "effort": 0.05}
    base = R._risk(0.0, 0.0, 1.0, 0.0)
    assert base == 0.0
    assert R._risk(0.4, 0.0, 1.0, 0.0) == pytest.approx(0.4)
    assert R._risk(0.0, 0.4, 1.0, 0.0) == pytest.approx(0.2)
    assert R._risk(0.0, 0.0, 0.5, 0.0) == pytest.approx(0.15)
    assert R._risk(0.0, 0.0, 1.0, 1.0) == pytest.approx(0.05)
    # a certain keystone never ranks safer than a certain non-keystone, whatever the other terms are
    assert R._risk(1.0, 0.0, 1.0, 0.0) > R._risk(0.0, 1.0, 0.0, 1.0)


def test_ranking_is_sorted_by_risk_and_ties_resolve_by_stable_order():
    r = analyze(generate("pancake_stack", 1), {}, runs=30, seed=1)
    risks = [e["risk"] for e in r["ranking"]]
    assert risks == sorted(risks)
    by = {e["id"]: e for e in r["elements"]}
    # equal status and no collapse: the removal that costs more reserve must not rank earlier
    greens = [e for e in r["ranking"] if e["status"] == "green" and not e["fallen"]]
    assert any(e["margin_ratio"] < 1.0 for e in greens)
    for a, b in zip(greens, greens[1:], strict=False):
        if a["p_keystone"] == b["p_keystone"] == 0 and a["mass_kg"] == b["mass_kg"]:
            assert a["margin_ratio"] >= b["margin_ratio"] - 1e-9
    assert by["sp1_1"]["status"] == "green"


def test_margin_ratio_reflects_reserve_lost_when_a_support_is_removed_without_collapse():
    sc = generate("pancake_stack", 1)
    an = Analyzer(sc)
    ids = an.ids
    o = an.removal(ids.index("sp1_1"), 0.6)
    assert o.fallen == [] and 0.5 < o.margin_ratio < 1.0


def test_damage_row_thresholds():
    assert damage.field_factor("crack_width_mm", 5.0)[0] == pytest.approx(0.90)
    assert damage.field_factor("crack_width_mm", 4.99)[0] == pytest.approx(0.95)
    assert damage.field_factor("crack_width_mm", 2.0)[0] == pytest.approx(0.95)
    assert damage.field_factor("crack_width_mm", 1.99)[0] == 1.0
    assert damage.field_factor("exposed_rebar", True)[0] < 1.0 and damage.field_factor("exposed_rebar", False)[0] == 1.0
    assert damage.field_factor("wetness", "dry")[0] == 1.0 and damage.field_factor("material", "steel")[0] == 1.0
    assert damage.field_factor("crack_pattern", "diagonal_shear")[0] == pytest.approx(0.90)


def test_documented_base_friction_range_is_pinned():
    assert damage.MU_BASE_RANGE == (0.45, 0.75)  # changing it changes every result: update the docs with it


@pytest.mark.parametrize(
    "case,seed,mu", [("arch_with_keystone", 0, 0.6), ("arch_with_keystone", 0, 0.45), ("pancake_stack", 0, 0.6)]
)
def test_standing_set_after_removal_is_admissible_and_maximal(case, seed, mu):
    """No dropped block (alone) could be added back: the repair step must have restored every block that can stand."""
    from subsurface.structure.equilibrium import EquilibriumModel

    sc = generate(case, seed)
    m = EquilibriumModel(sc)
    s0 = m.standing_set(mu)
    for x in range(m.nb):
        s1 = m.standing_set(mu, removed=frozenset([x]), start=s0)
        assert m.admissible(s1, mu)[0]
        for b in range(m.nb):
            if b != x and s0[b] and not s1[b]:
                t = s1.copy()
                t[b] = True
                assert not m.admissible(t, mu)[0], f"{sc.elements[b].id} could stand after removing {sc.elements[x].id}"


# ---- ITERATION_008 security review fixes (SEC-052..054) --------------------------------------------------------------
def test_zero_reserve_before_removal_is_not_read_as_no_loss(monkeypatch):
    sc = generate("pancake_stack", 1)
    an = Analyzer(sc)
    monkeypatch.setattr(type(an.model), "margin", lambda self, s, mu: 0.0)
    o = an.removal(an.ids.index("sp1_1"), 0.6)
    assert o.fallen == [] and o.margin_ratio == 0.0


def test_pieces_that_are_already_unstable_are_flagged_red_with_a_reason():
    sc = generate("arch_with_keystone", 3)
    sheet = {
        "wetness": _rec("flooded"),
        "connection_state": _rec("failed"),
        "heat_fire": _rec("burned"),
        "trend": _rec("growing"),
    }
    r = analyze(sc, sheet, runs=20, seed=0)
    bad = [e for e in r["elements"] if not e["intact_standing"]]
    assert bad, "this sheet should make the arch fail at typical friction"
    for e in bad:
        assert e["status"] == "red" and e["reason"].startswith("Already unstable") and e["p_keystone"] == 1.0


def test_whatif_friction_is_limited_to_the_sampled_range_and_reports_the_table_status():
    sc = generate("lintel_on_two_columns", 0)
    for mu in (0.81, 1.0, 1.5):
        with pytest.raises(E.InputValidationError):
            whatif(sc, "lintel", mu)
    w = whatif(sc, "lintel", 0.6)
    assert w["mu_in_sampled_range"] is True and w["damage_table_status"] == "unreviewed"
    assert whatif(sc, "lintel", 0.2)["mu_in_sampled_range"] is False
