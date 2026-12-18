"""ITERATION_007: scene model, generator and invariants (known ground truth, not just 'not None')."""

import math

import numpy as np
import pytest

from subsurface import errors as E
from subsurface.structure.generator import CASES, generate, rest_model_falls
from subsurface.structure.scene import Element, Scene, box_vertices


def _box(eid, c, s, mat="concrete"):
    return {"id": eid, "kind": "block", "material": mat, "vertices": box_vertices(c, s).tolist()}


def _scene(*els, **kw):
    return {"name": "t", "ground_z": 0.0, "elements": list(els), **kw}


def test_box_volume_mass_and_centroid_match_hand_calculation():
    e = Element.build("a", "block", "concrete", box_vertices((1, 2, 0.5), (2, 1, 1)))
    assert e.volume_m3 == pytest.approx(2.0)
    assert e.mass_kg == pytest.approx(4800.0)  # 2 m3 * 2400 kg/m3
    assert e.centroid == pytest.approx([1, 2, 0.5])


def test_wedge_volume_matches_formula():
    # triangular prism: base 2 x 1 right triangle (area 1), length 3 -> 3 m3
    v = [[0, 0, 0], [2, 0, 0], [0, 1, 0], [0, 0, 3], [2, 0, 3], [0, 1, 3]]
    e = Element.build("w", "block", "masonry", np.array(v, float))
    assert e.volume_m3 == pytest.approx(3.0)


@pytest.mark.parametrize("case", list(CASES))
def test_generator_is_deterministic_and_seed_sensitive(case):
    a, b = generate(case, 5), generate(case, 5)
    assert a.content_hash() == b.content_hash()
    assert generate(case, 6).content_hash() != a.content_hash()


@pytest.mark.parametrize("case", list(CASES))
def test_generated_scenes_are_valid_and_grounded(case):
    sc = generate(case, 2)
    assert sc.validate() == []  # no warnings: every element has a contact path to the ground
    if sc.truth:
        ids = {e.id for e in sc.elements}
        assert set(sc.truth["critical"]) | set(sc.truth["non_critical"]) <= ids
        assert not set(sc.truth["critical"]) & set(sc.truth["non_critical"])


def test_round_trip_through_dict_keeps_the_hash():
    sc = generate("arch_with_keystone", 1)
    again = Scene.from_dict(sc.to_dict())
    assert again.content_hash() == sc.content_hash()


def test_arch_has_keystone_and_it_is_the_crown():
    sc = generate("arch_with_keystone", 4)
    k = sc.truth["keystone_of_interest"]
    crown = sc.element(k)
    tops = [e.vertices[:, 2].max() for e in sc.elements if e.id.startswith("v")]
    assert crown.vertices[:, 2].max() == pytest.approx(max(tops))
    assert abs(crown.centroid[0]) < 1e-6  # on the symmetry axis


def test_lean_to_slab_touches_wall_and_ground_but_is_not_critical():
    sc = generate("lean_to_slab", 7)
    names = {i: e.id for i, e in enumerate(sc.elements)}
    pairs = {(names[i], names[j] if j >= 0 else "ground") for i, j in sc.contacts()}
    assert ("wall", "slab") in pairs and ("slab", "ground") in pairs
    assert sc.truth["critical"] == ["wall"]


def test_rest_model_agrees_with_hand_reasoning_on_lintel():
    sc = generate("lintel_on_two_columns", 0)
    assert rest_model_falls(sc, {"col_left"}) == {"lintel"}  # lintel's centre is no longer over both supports
    assert rest_model_falls(sc, {"loose_block"}) == set()
    assert rest_model_falls(sc, set()) == set()  # nothing falls in the intact scene


def test_pancake_two_support_layer_is_critical_and_four_support_layer_is_not():
    sc = generate("pancake_stack", 0)
    assert {"sp0_0", "sp0_1"} <= set(sc.truth["critical"])
    assert all(f"sp1_{k}" in sc.truth["non_critical"] for k in range(4))


def test_staged_cavity_is_free_and_victim_is_in_it():
    sc = generate("staged_cavity", 0)
    lo, hi = sc.cavity
    assert all(l <= c <= h for c, l, h in zip(sc.victim_m, lo, hi, strict=False))
    assert sc.victim_m[2] < -3.0  # below ground level, as in a collapsed building


# ---- rejections --------------------------------------------------------------------------------------------------
def _expect(scene, code=E.BAD_SCENE):
    with pytest.raises(E.InputValidationError) as ei:
        Scene.from_dict(scene)
    assert ei.value.code == code
    return str(ei.value)


def test_rejects_nan_and_inf_and_bool():
    for bad in (float("nan"), float("inf"), True):
        v = box_vertices((0, 0, 0.5), (1, 1, 1)).tolist()
        v[0][0] = bad
        _expect(_scene({"id": "a", "kind": "block", "material": "concrete", "vertices": v}))


def test_rejects_overlap_but_accepts_touching():
    a, b = _box("a", (0, 0, 0.5), (1, 1, 1)), _box("b", (1.0, 0, 0.5), (1, 1, 1))
    Scene.from_dict(_scene(a, b))  # sharing a face is fine
    assert "interpenetrate" in _expect(_scene(a, _box("b", (0.5, 0, 0.5), (1, 1, 1))))


def test_rejects_non_convex_degenerate_and_below_ground():
    pts = box_vertices((0, 0, 0.5), (1, 1, 1)).tolist() + [[0, 0, 0.5]]  # interior point: not a corner
    _expect(_scene({"id": "a", "kind": "block", "material": "concrete", "vertices": pts}))
    flat = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]]
    _expect(_scene({"id": "f", "kind": "block", "material": "concrete", "vertices": flat}))
    _expect(_scene(_box("low", (0, 0, -1), (1, 1, 1))))


def test_rejects_bad_ids_unknown_fields_and_oversize():
    _expect(_scene({**_box("bad id!", (0, 0, 0.5), (1, 1, 1))}))
    _expect(_scene({**_box("a", (0, 0, 0.5), (1, 1, 1)), "evil": 1}))
    _expect({"name": "x", "elements": [], "ground_z": 0})
    many = [_box(f"b{i}", (i * 2.0, 0, 0.5), (1, 1, 1)) for i in range(501)]
    _expect(_scene(*many), E.SCENE_TOO_LARGE)
    _expect(_scene(_box("a", (500, 0, 0.5), (1, 1, 1))))  # outside +/-100 m


def test_rejects_victim_inside_element_and_cavity_overlap_and_duplicate_ids():
    a = _box("a", (0, 0, 0.5), (1, 1, 1))
    assert "victim" in _expect(_scene(a, victim_m=[0, 0, 0.5]))
    _expect(_scene(a, cavity={"min": [-0.4, -0.4, 0.1], "max": [0.4, 0.4, 0.9]}))
    _expect(_scene(a, a))


def test_floating_element_gives_a_warning_not_an_error():
    sc = Scene.from_dict(_scene(_box("a", (0, 0, 0.5), (1, 1, 1)), _box("hover", (5, 0, 3), (1, 1, 1))))
    assert any("hover" in w for w in sc.validate())


def test_truth_must_reference_existing_ids():
    _expect(_scene(_box("a", (0, 0, 0.5), (1, 1, 1)), truth={"critical": ["ghost"]}))


def test_unknown_case_and_bad_seed():
    with pytest.raises(E.InputValidationError) as ei:
        generate("nope", 0)
    assert ei.value.code == E.UNKNOWN_CASE
    with pytest.raises(E.InputValidationError):
        generate("random_pile", -1)


def test_hash_ignores_float_noise_below_a_micrometre():
    a = generate("random_pile", 1).to_dict()
    b = generate("random_pile", 1).to_dict()
    b["elements"][0]["vertices"][0][0] += 1e-9
    assert Scene.from_dict(a).content_hash() == Scene.from_dict(b).content_hash()


def test_mass_is_density_times_volume_for_all_materials():
    from subsurface.structure.scene import MATERIAL_DENSITY

    for m, d in MATERIAL_DENSITY.items():
        e = Element.build("a", "block", m, box_vertices((0, 0, 0.5), (1, 1, 1)))
        assert math.isclose(e.mass_kg, d)
