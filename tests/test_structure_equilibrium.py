"""ITERATION_008: equilibrium solver against closed-form answers (not just 'it returns something')."""

import math

import numpy as np
import pytest

from subsurface import errors as E
from subsurface.structure.equilibrium import MAX_BLOCKS_ANALYSED, EquilibriumModel
from subsurface.structure.generator import generate
from subsurface.structure.scene import Element, Scene, box_vertices


def _blk(eid, c, s, mat="concrete"):
    return Element.build(eid, "block", mat, box_vertices(c, s))


def _incline(theta_deg):
    th = math.radians(theta_deg)
    run = 6.0
    rise = run * math.tan(th)
    wv = np.array([[x, y, z] for (x, z) in ((0, 0), (run, 0), (0, rise)) for y in (-2, 2)], float)
    wedge = Element.build("wedge", "block", "concrete", wv)
    n = np.array([math.sin(th), 0, math.cos(th)])
    c = np.array([run / 2, 0, rise / 2]) + n * 0.25
    rot = np.array([[math.cos(th), 0, math.sin(th)], [0, 1, 0], [-math.sin(th), 0, math.cos(th)]])
    blk = Element.build("blk", "block", "concrete", box_vertices((0, 0, 0), (1, 1, 0.5)) @ rot.T + c)
    return Scene("incline", 0.0, [wedge, blk])


@pytest.mark.parametrize(
    "b,h,mu", [(1.0, 0.5, 0.6), (0.4, 1.0, 0.6), (0.5, 0.5, 0.3), (0.3, 1.5, 0.9), (2.0, 1.0, 0.45)]
)
def test_flat_block_margin_is_min_of_sliding_and_tipping(b, h, mu):
    """Horizontal load factor at which a block on flat ground slides (mu) or tips (b/h)."""
    sc = Scene("t", 0.0, [_blk("a", (0, 0, h / 2), (b, 1, h))])
    m = EquilibriumModel(sc)
    s = m.standing_set(mu)
    assert s.all()
    assert m.margin(s, mu) == pytest.approx(min(mu, b / h), abs=1e-6)


@pytest.mark.parametrize("mu", [0.3, 0.4, 0.6, 0.9])
def test_block_on_incline_slides_exactly_when_tan_theta_exceeds_mu(mu):
    theta = math.degrees(math.atan(mu))
    stays = EquilibriumModel(_incline(theta - 0.3))
    slides = EquilibriumModel(_incline(theta + 0.3))
    assert stays.standing_set(mu)[1]
    assert not slides.standing_set(mu)[1]
    assert stays.standing_set(mu)[0] and slides.standing_set(mu)[0]  # the wedge itself stands in both


def test_stacked_blocks_stand_when_centred_and_fall_when_overhanging_past_the_edge():
    ok = Scene("t", 0.0, [_blk("lo", (0, 0, 0.5), (1, 1, 1)), _blk("hi", (0.45, 0, 1.5), (1, 1, 1))])  # COM 0.45 < 0.5
    bad = Scene("t", 0.0, [_blk("lo", (0, 0, 0.5), (1, 1, 1)), _blk("hi", (0.55, 0, 1.5), (1, 1, 1))])  # COM 0.55 > 0.5
    assert EquilibriumModel(ok).standing_set(0.6).all()
    s = EquilibriumModel(bad).standing_set(0.6)
    assert s.tolist() == [True, False]


def test_mass_and_weights_do_not_change_the_answer_only_the_geometry_does():
    """Scaling the density of every block must not change who stands (statics is scale-free)."""
    a = Scene("t", 0.0, [_blk("lo", (0, 0, 0.5), (1, 1, 1), "timber"), _blk("hi", (0.45, 0, 1.5), (1, 1, 1), "timber")])
    b = Scene("t", 0.0, [_blk("lo", (0, 0, 0.5), (1, 1, 1), "steel"), _blk("hi", (0.45, 0, 1.5), (1, 1, 1), "steel")])
    assert EquilibriumModel(a).standing_set(0.6).tolist() == EquilibriumModel(b).standing_set(0.6).tolist()


def test_lintel_stands_intact_falls_without_a_column_and_columns_stand_without_lintel():
    sc = generate("lintel_on_two_columns", 1)
    m = EquilibriumModel(sc)
    ids = [e.id for e in sc.elements]
    assert m.standing_set(0.6).all()
    for col in ("col_left", "col_right"):
        s = m.standing_set(0.6, removed=frozenset([ids.index(col)]))
        assert not s[ids.index("lintel")]
        assert s[ids.index("loose_block")]
    s = m.standing_set(0.6, removed=frozenset([ids.index("lintel")]))
    assert s[ids.index("col_left")] and s[ids.index("col_right")]


def test_arch_stands_with_friction_and_loses_the_crown_keystone_collapse():
    sc = generate("arch_with_keystone", 3)
    m = EquilibriumModel(sc)
    ids = [e.id for e in sc.elements]
    assert m.standing_set(0.6).all()
    crown = ids.index(sc.truth["keystone_of_interest"])
    after = m.standing_set(0.6, removed=frozenset([crown]))
    assert after.sum() < len(ids) - 1 - 2  # several voussoirs lose support, not just the removed one


def test_arch_with_very_low_friction_does_not_stand_even_intact():
    m = EquilibriumModel(generate("arch_with_keystone", 3))
    assert not m.standing_set(0.3).all()


@pytest.mark.parametrize("case", ["arch_with_keystone", "pancake_stack", "staged_cavity", "lean_to_slab"])
def test_standing_set_only_grows_with_friction(case):
    m = EquilibriumModel(generate(case, 2))
    prev = np.zeros(m.nb, dtype=bool)
    for mu in (0.1, 0.2, 0.3, 0.45, 0.6, 0.9):
        cur = m.standing_set(mu)
        assert (cur | ~prev).all()  # nobody who stood at lower friction falls at higher friction
        prev = cur


def test_lean_to_stands_and_wall_removal_drops_the_slab():
    sc = generate("lean_to_slab", 4)
    ids = [e.id for e in sc.elements]
    m = EquilibriumModel(sc)
    assert m.standing_set(0.6).all()
    s = m.standing_set(0.6, removed=frozenset([ids.index("wall")]))
    assert not s[ids.index("slab")] and s[ids.index("loose_block")]


def test_margin_is_zero_when_nothing_stands_and_positive_for_a_standing_arch():
    sc = generate("arch_with_keystone", 3)
    m = EquilibriumModel(sc)
    assert m.margin(np.zeros(m.nb, dtype=bool), 0.6) == 0.0
    assert 0.0 < m.margin(m.standing_set(0.6), 0.6) < 0.5


def test_refuses_oversized_scenes():
    els = [_blk(f"b{i}", (i * 2.0, 0, 0.5), (1, 1, 1)) for i in range(MAX_BLOCKS_ANALYSED + 1)]
    with pytest.raises(E.InputValidationError) as ei:
        EquilibriumModel(Scene("big", 0.0, els))
    assert ei.value.code == E.SCENE_TOO_LARGE


def test_time_budget_is_enforced_with_its_own_error_code():
    with pytest.raises(E.InputValidationError) as ei:
        EquilibriumModel(generate("pancake_stack", 0), deadline=0.0)
    assert ei.value.code == E.ANALYSIS_TIMEOUT
    m = EquilibriumModel(generate("pancake_stack", 0), deadline=1e18)
    m.deadline = 0.0
    with pytest.raises(E.InputValidationError) as ei:
        m.standing_set(0.6)
    assert ei.value.code == E.ANALYSIS_TIMEOUT


def test_lp_time_limit_is_passed_to_highs(monkeypatch):
    import subsurface.structure.equilibrium as EQ

    seen = {}
    real = EQ.linprog

    def spy(*a, **k):
        seen["opts"] = k.get("options")
        return real(*a, **k)

    monkeypatch.setattr(EQ, "linprog", spy)
    m = EquilibriumModel(generate("lintel_on_two_columns", 0), deadline=__import__("time").monotonic() + 50)
    m.standing_set(0.6)
    assert 0 < seen["opts"]["time_limit"] <= 50


def test_solver_timeout_status_becomes_a_timeout_error(monkeypatch):
    import subsurface.structure.equilibrium as EQ

    m = EquilibriumModel(generate("lintel_on_two_columns", 0))
    monkeypatch.setattr(EQ, "linprog", lambda *a, **k: type("R", (), {"status": 1, "x": None})())
    with pytest.raises(E.InputValidationError) as ei:
        m.standing_set(0.6)
    assert ei.value.code == E.ANALYSIS_TIMEOUT


def test_margin_numerical_failure_is_an_error_not_zero(monkeypatch):
    import subsurface.structure.equilibrium as EQ

    m = EquilibriumModel(generate("lintel_on_two_columns", 0))
    s = m.standing_set(0.6)
    monkeypatch.setattr(EQ, "linprog", lambda *a, **k: type("R", (), {"status": 4, "x": None})())
    with pytest.raises(E.InputValidationError):
        m.margin(s, 0.6)


def test_too_many_contact_points_are_refused(monkeypatch):
    import subsurface.structure.equilibrium as EQ

    monkeypatch.setattr(EQ, "MAX_LP_COLUMNS", 16)
    with pytest.raises(E.InputValidationError) as ei:
        EquilibriumModel(generate("pancake_stack", 0))
    assert ei.value.code == E.SCENE_TOO_LARGE


def test_contact_normals_are_unit_and_point_from_lower_to_upper_block():
    sc = generate("pancake_stack", 0)
    m = EquilibriumModel(sc)
    for c in m.contacts:
        assert np.linalg.norm(c.n) == pytest.approx(1.0)
        if c.j >= 0:
            assert c.n[2] > 0.9  # horizontal contact patches between stacked layers
            assert sc.elements[c.i].centroid[2] < sc.elements[c.j].centroid[2]


# ---- QA-008-01: a sliver overlap at a block corner must not become a side contact that holds the block up -------------------
def _two_layer(seed):
    import numpy as np

    from subsurface.structure.scene import Element, Scene, box_vertices

    rng = np.random.default_rng(seed)
    els, h, x = [], 0.4, -2.0
    for i in range(int(rng.integers(2, 5))):
        w = rng.uniform(0.4, 1.0)
        x += rng.uniform(0.05, 0.6)
        els.append(Element.build(f"B{i}", "block", "concrete", box_vertices((x + w / 2, 0, h / 2), (w, 1.0, h))))
        x += w
    xs = -2.0
    for i in range(int(rng.integers(1, 4))):
        w = rng.uniform(0.5, 1.6)
        xs += rng.uniform(0.0, 0.8)
        if xs + w > x + 0.5:
            break
        els.append(Element.build(f"T{i}", "block", "concrete", box_vertices((xs + w / 2, 0, 1.5 * h), (w, 1.0, h))))
        xs += w + 0.02
    return Scene("p", 0.0, els)


@pytest.mark.parametrize("seed,removed", [(59, "B0"), (470, "B2")])
def test_sliver_corner_overlap_does_not_hold_a_block_up(seed, removed):
    from subsurface.structure.removal import Analyzer

    sc = _two_layer(seed)
    an = Analyzer(sc)
    assert "T0" in an.removal(an.ids.index(removed), 0.6).fallen  # its centre of mass is clearly outside what is left


def test_two_layer_piles_agree_with_the_rest_model_except_within_contact_tolerance():
    """Known limit (QA-008-02): contact patches are grown by 2 cm, so a block whose centre of mass is within about
    2 cm of its support edge can be called standing. Larger misses must not occur on these 60 piles."""
    from subsurface.structure.generator import rest_model_falls
    from subsurface.structure.removal import Analyzer

    n = miss = 0
    for seed in range(60):
        sc = _two_layer(seed)
        try:
            sc.validate()
        except Exception:
            continue
        an = Analyzer(sc)
        s0 = an.intact(0.6)
        r0 = rest_model_falls(sc, set())
        for x, e in enumerate(sc.elements):
            if s0[x]:
                n += 1
                if (rest_model_falls(sc, {e.id}) - r0 - {e.id}) - set(an.removal(x, 0.6).fallen):
                    miss += 1
    assert n > 200 and miss <= 0.02 * n
