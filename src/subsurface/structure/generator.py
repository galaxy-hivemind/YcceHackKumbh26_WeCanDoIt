"""Seeded synthetic rubble scenes with designated truth (ITERATION_007).

Truth is stored as ``critical`` (removing the element leaves some other element without support) and ``non_critical``.
Two bases, stated in every case's ``truth.basis``:
  * flat resting cases (lintel, pancake, staged cavity): derived by the independent *rest model* below (an element
    falls when its centre of mass leaves the polygon spanned by the tops of its supporters, cascading). It does NOT use
    the ITERATION_008 stability solver, so the solver can later be checked against it;
  * arch and lean-to: by a mechanism argument that assumes low friction (recorded in ``truth.assumptions``).
Generator and later solver share simplifications (rigid blocks, no mortar, point loads), so agreement is a best case.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from .. import errors as E
from .scene import CONTACT_TOL_M, Element, Scene, box_vertices

CASES = {
    "arch_with_keystone": "Thin masonry arch on two piers; the crown voussoir is the keystone of interest.",
    "lintel_on_two_columns": "A lintel resting on two columns plus a loose block; removing a column drops the lintel.",
    "lean_to_slab": "A slab leaning on a wall block (a lean-to void).",
    "pancake_stack": "Slabs stacked on spacers, with different numbers of supports per layer.",
    "random_pile": "A skyline of stacked blocks; random, no designated truth.",
    "staged_cavity": "Demo scene: a corridor cavity between two walls under a roof slab, debris on top, victim inside.",
}


def _box(eid: str, centre, size, mat="concrete", kind="block") -> Element:
    return Element.build(eid, kind, mat, box_vertices(centre, size))


def _rot_y(pts: np.ndarray, centre, ang: float) -> np.ndarray:
    c, s = math.cos(ang), math.sin(ang)
    r = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return (pts - centre) @ r.T + centre


# ------------------------------------------------------------------------------------------------------------------
# independent rest model (used for truth of flat resting scenes, and by tests)
# ------------------------------------------------------------------------------------------------------------------
def rest_model_falls(scene: Scene, removed: set[str]) -> set[str]:
    """Elements that fall when ``removed`` are taken away, under the simple rest model. Valid only for flat resting
    scenes (boxes on boxes): an element on the ground is stable; otherwise it stays only while its centre of mass
    (x, y) lies inside the convex polygon of the top vertices of the supporters directly below it."""
    els = [e for e in scene.elements if e.id not in removed]
    idx = {e.id: e for e in els}
    below: dict[str, list[str]] = {e.id: [] for e in els}
    for e in els:
        for o in els:
            if o.id == e.id:
                continue
            gap = e.vertices[:, 2].min() - o.vertices[:, 2].max()
            if abs(gap) <= CONTACT_TOL_M and _xy_overlap(e, o):
                below[e.id].append(o.id)
    on_ground = {e.id for e in els if e.vertices[:, 2].min() <= scene.ground_z + CONTACT_TOL_M}
    fallen: set[str] = set()
    changed = True
    while changed:
        changed = False
        for e in els:
            if e.id in fallen or e.id in on_ground:
                continue
            sup = [o for o in below[e.id] if o not in fallen]
            if not sup or not _com_inside(e, [idx[o] for o in sup]):
                fallen.add(e.id)
                changed = True
    return fallen


def _xy_overlap(a: Element, b: Element) -> bool:
    (alo, ahi), (blo, bhi) = a.aabb(), b.aabb()
    return bool(alo[0] < bhi[0] and blo[0] < ahi[0] and alo[1] < bhi[1] and blo[1] < ahi[1])


def _com_inside(e: Element, supporters: list[Element]) -> bool:
    pts = []
    for o in supporters:
        top = o.vertices[:, 2].max()
        pts.extend(o.vertices[o.vertices[:, 2] >= top - CONTACT_TOL_M][:, :2])
    pts = np.array(pts)
    com = e.centroid[:2]
    try:
        hull = ConvexHull(pts)
    except QhullError:
        return False  # collinear or a single point: no area to stand on
    return bool(np.all(hull.equations[:, :2] @ com + hull.equations[:, 2] < -1e-9))


def _truth_from_rest_model(scene: Scene, skip: set[str], basis: str) -> dict:
    crit, non = [], []
    for e in scene.elements:
        if e.id in skip:
            continue
        (crit if rest_model_falls(scene, {e.id}) else non).append(e.id)
    return {
        "critical": crit,
        "non_critical": non,
        "keystone_of_interest": None,
        "basis": basis,
        "assumptions": {"model": "rest model: centre of mass inside the support polygon, cascading"},
    }


# ------------------------------------------------------------------------------------------------------------------
# cases
# ------------------------------------------------------------------------------------------------------------------
def _arch(rng: np.random.Generator, g: float) -> Scene:
    k = int(rng.choice([3, 4]))
    n = 2 * k + 1
    r_in = float(rng.uniform(1.8, 2.2))
    t, depth, pier_h = 0.5, 1.0, 1.0
    r_out = r_in + t
    zc = g + pier_h
    els: list[Element] = []
    for side, sgn in (("left", -1.0), ("right", 1.0)):
        xc = sgn * (r_in + r_out) / 2
        els.append(_box(f"pier_{side}", (xc, 0.0, g + pier_h / 2), (t, depth, pier_h), "masonry"))
    for i in range(n):
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
        pts = np.array(
            [
                [r * math.cos(a), y, zc + r * math.sin(a)]
                for r in (r_in, r_out)
                for a in (a0, a1)
                for y in (-depth / 2, depth / 2)
            ]
        )
        els.append(Element.build(f"v{i}", "block", "masonry", pts))
    els.append(_box("loose_block", (r_out + 2.0, 0.0, g + 0.3), (0.6, 0.6, 0.6), "masonry"))
    crown = f"v{k}"
    truth = {
        "critical": [e.id for e in els if e.id != "loose_block"],
        "non_critical": ["loose_block"],
        "keystone_of_interest": crown,
        "basis": (
            "mechanism argument: a thin dry-stone semicircular arch becomes a mechanism if any voussoir or pier "
            "is removed; the loose block supports nothing"
        ),
        "assumptions": {"friction_coefficient_max": 0.3, "mortar": False},
    }
    return Scene("arch with keystone", g, els, truth=truth)


def _lintel(rng: np.random.Generator, g: float) -> Scene:
    span = float(rng.uniform(2.6, 3.4))
    h = float(rng.uniform(1.8, 2.2))
    els = [
        _box("col_left", (-span / 2, 0.0, g + h / 2), (0.5, 0.5, h), "reinforced_concrete", "column"),
        _box("col_right", (span / 2, 0.0, g + h / 2), (0.5, 0.5, h), "reinforced_concrete", "column"),
        _box("lintel", (0.0, 0.0, g + h + 0.2), (span + 1.0, 0.6, 0.4), "reinforced_concrete", "beam"),
        _box("loose_block", (span / 2 + 2.0, 0.0, g + 0.25), (0.5, 0.5, 0.5), "concrete"),
    ]
    sc = Scene("lintel on two columns", g, els)
    sc.truth = _truth_from_rest_model(
        sc, set(), "independent rest model (centre of mass inside the support polygon of the remaining supporters)"
    )
    return sc


def _lean_to(rng: np.random.Generator, g: float) -> Scene:
    ang = math.radians(float(rng.uniform(62, 72)))
    length, thick = 3.0, 0.3
    wall = _box(
        "wall", (0.0, 0.0, g + 1.5), (1.0, 3.0, 3.0), "concrete"
    )  # 1 m thick: a 0.5 m wall tips (found by the 008 solver)
    cen = np.array([2.0, 0.0, g + 1.5])
    pts = box_vertices(cen, (length, 2.0, thick))
    pts = _rot_y(pts, cen, ang)  # upper end leans toward the wall (-x); the 007 version leaned away (found by 008)
    pts[:, 2] += g - pts[:, 2].min()
    pts[:, 0] += 0.5 - pts[:, 0].min()  # the leftmost vertex touches the wall face at x = +0.5
    slab = Element.build("slab", "slab", "reinforced_concrete", pts)
    loose = _box("loose_block", (5.0, 0.0, g + 0.25), (0.5, 0.5, 0.5), "concrete")
    truth = {
        "critical": ["wall"],
        "non_critical": ["slab", "loose_block"],
        "keystone_of_interest": "wall",
        "basis": (
            "mechanism argument: a slab leaning on a wall falls or slides if the wall is removed; "
            "the wall stands without the slab"
        ),
        "assumptions": {"friction_coefficient_max": 0.3},
    }
    return Scene("lean-to slab", g, [wall, slab, loose], truth=truth)


def _pancake(rng: np.random.Generator, g: float) -> Scene:
    layers = int(rng.integers(3, 5))
    els: list[Element] = []
    z = g
    for L in range(layers):
        spacer_h = 0.5
        corners = [(-1.2, -1.0), (1.2, -1.0), (1.2, 1.0), (-1.2, 1.0)]
        if L == 0:
            corners = [(-1.2, 0.0), (1.2, 0.0)]  # two supports only: both are critical
        for s, (cx, cy) in enumerate(corners):
            jx, jy = rng.uniform(-0.08, 0.08, 2)  # general position: never exactly on a support-polygon edge
            els.append(_box(f"sp{L}_{s}", (cx + jx, cy + jy, z + spacer_h / 2), (0.4, 0.4, spacer_h)))
        z += spacer_h
        els.append(_box(f"slab{L}", (0.0, 0.0, z + 0.15), (3.4, 3.0, 0.3), "reinforced_concrete", "slab"))
        z += 0.3
    sc = Scene("pancake stack", g, els)
    sc.truth = _truth_from_rest_model(
        sc, set(), "independent rest model (centre of mass inside the support polygon of the remaining supporters)"
    )
    return sc


def _random_pile(rng: np.random.Generator, g: float) -> Scene:
    cols = int(rng.integers(5, 9))
    els: list[Element] = []
    for c in range(cols):
        z = g
        for k in range(int(rng.integers(1, 5))):
            h = float(rng.uniform(0.3, 0.8))
            els.append(
                _box(f"b{c}_{k}", (c * 0.6, 0.0, z + h / 2), (0.6, 0.6, h), str(rng.choice(["concrete", "masonry"])))
            )
            z += h
    return Scene("random pile", g, els)


def _staged(rng: np.random.Generator, g: float) -> Scene:
    h = 1.0
    els = [
        _box("wall_L_low", (-1.25, 0.0, g + h / 2), (0.5, 4.0, h), "masonry"),
        _box("wall_L_high", (-1.25, 0.0, g + h * 1.5), (0.5, 4.0, h), "masonry"),
        _box("wall_R_low", (1.25, 0.0, g + h / 2), (0.5, 4.0, h), "masonry"),
        _box("wall_R_high", (1.25, 0.0, g + h * 1.5), (0.5, 4.0, h), "masonry"),
        _box("roof_slab", (0.0, 0.0, g + 2 * h + 0.2), (4.0, 4.4, 0.4), "reinforced_concrete", "slab"),
    ]
    top = g + 2 * h + 0.4
    for i, (x, y) in enumerate([(-0.6, -1.0), (0.5, 0.4), (-0.2, 1.3)]):
        s = float(rng.uniform(0.4, 0.7))
        els.append(_box(f"debris_{i}", (x, y, top + s / 2), (s, s, s)))
    sc = Scene("staged cavity", g, els)
    sc.cavity = ((-1.0, -2.0, g), (1.0, 2.0, g + 2 * h))
    sc.victim_m = (0.0, 0.0, g + 0.45)
    sc.truth = _truth_from_rest_model(
        sc, set(), "independent rest model (centre of mass inside the support polygon of the remaining supporters)"
    )
    return sc


_BUILDERS = {
    "arch_with_keystone": (_arch, 0.0),
    "lintel_on_two_columns": (_lintel, 0.0),
    "lean_to_slab": (_lean_to, 0.0),
    "pancake_stack": (_pancake, 0.0),
    "random_pile": (_random_pile, 0.0),
    "staged_cavity": (_staged, -4.0),
}


def generate(case: str, seed: int = 0) -> Scene:
    """Deterministic: the same (case, seed) gives the same scene hash. Raises UNKNOWN_CASE for other names."""
    if case not in _BUILDERS:
        raise E.InputValidationError(f"unknown case '{case}'", code=E.UNKNOWN_CASE)
    if isinstance(seed, bool) or not isinstance(seed, int) or not (0 <= seed < 2**31):
        raise E.InputValidationError("seed must be an integer 0..2^31-1", code=E.BAD_PARAMETER)
    fn, g = _BUILDERS[case]
    sc = fn(np.random.default_rng(seed), g)
    sc.case, sc.seed = case, seed
    sc.validate()
    return sc
