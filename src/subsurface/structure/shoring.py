"""Shoring placement and Factor of Safety under a rescuer load (ITERATION_011). Screening estimate only.

!!! Every strength, stiffness and prop value below is an ENGINEERING ASSUMPTION chosen conservatively by the developers.
None comes from a design code or a test programme and none has been reviewed by a civil engineer (status: UNREVIEWED).

A box-like element (slab, lintel, beam) is treated as a one-way beam along its longer horizontal axis, supported where
other elements touch its underside, loaded by its own weight, the weight of whatever rests on it, a rescuer point load
and a lateral aftershock load. The beam is solved with an OpenSeesPy elastic beam-column model. Factor of Safety =
capacity / demand for the governing check (bending incl. lateral, shear, prop capacity). Props are placed by
a greedy search. Not modelled: support (wall) capacity, connections, punching, dynamics, soil, load spreading across the
width. Never a certificate.
"""

from __future__ import annotations

import math
import threading
import time

import numpy as np

from .. import errors as E
from .damage import _matches
from .scene import MATERIAL_DENSITY, Scene

REVIEW_STATUS = "unreviewed"
G = 9.81
NOTICE = (
    "Screening estimate on a simulated or entered scene. Strengths, prop values and loads are developer assumptions, "
    "not reviewed by a civil engineer. A Factor of Safety here is not an engineering approval; lower risk, not safe."
)
MAX_PROPS = 8
MAX_MESH = 160
TIME_BUDGET_S = 20.0
TARGET_FOS_DEFAULT = 2.0
RESCUER_KG_DEFAULT = 200.0
AFTERSHOCK_FRAC_DEFAULT = 0.10  # lateral load as a fraction of the beam's vertical load (assumption)
STRENGTH_RANGE = 0.20  # +- 20 % on material strength
SUPPORT_TOL_M = 0.05

# material: E (Pa), effective flexural strength (Pa), shear strength (Pa). ASSUMPTIONS, conservative, unreviewed.
MATERIALS = {
    "concrete": {"E": 25e9, "f_flex": 2.0e6, "f_shear": 0.8e6},
    "reinforced_concrete": {"E": 25e9, "f_flex": 10.0e6, "f_shear": 1.0e6},
    "masonry": {"E": 5e9, "f_flex": 0.5e6, "f_shear": 0.3e6},
    "steel": {"E": 200e9, "f_flex": 250e6, "f_shear": 145e6},
    "timber": {"E": 10e9, "f_flex": 24e6, "f_shear": 2.5e6},
    "mixed": {"E": 5e9, "f_flex": 0.5e6, "f_shear": 0.3e6},
}
# generic adjustable steel prop (assumed): tube section, pinned-pinned, knock-down for imperfection and base seating
PROP = {
    "od_m": 0.060,
    "wall_m": 0.003,
    "E": 200e9,
    "fy": 250e6,
    "knockdown": 0.5,
    "across_spacing_m": 1.0,
    "min_h_m": 0.3,
}
# multipliers on strength and stiffness from the sheet (all <= 1; strongest matching row per field)
STRENGTH_TABLE: list[dict] = [
    {"field": "crack_width_mm", "when": ">=5", "factor": 0.70, "why": "wide cracks reduce the effective section"},
    {"field": "crack_width_mm", "when": ">=2", "factor": 0.85, "why": "moderate cracks"},
    {"field": "crack_pattern", "when": "diagonal_shear", "factor": 0.75, "why": "shear cracking"},
    {"field": "spalling", "when": "severe", "factor": 0.80, "why": "lost cover and section"},
    {"field": "spalling", "when": "minor", "factor": 0.95, "why": "minor section loss"},
    {"field": "exposed_rebar", "when": "true", "factor": 0.80, "why": "exposed or damaged reinforcement"},
    {"field": "corrosion", "when": "heavy", "factor": 0.80, "why": "section loss from corrosion"},
    {"field": "corrosion", "when": "light", "factor": 0.95, "why": "light corrosion"},
    {"field": "heat_fire", "when": "burned", "factor": 0.60, "why": "fire weakens concrete, steel and timber"},
    {"field": "heat_fire", "when": "heat_exposed", "factor": 0.85, "why": "heat exposure"},
    {"field": "wetness", "when": "flooded", "factor": 0.90, "why": "saturated material"},
    {"field": "connection_state", "when": "failed", "factor": 0.80, "why": "failed end connections"},
    {"field": "trend", "when": "growing", "factor": 0.90, "why": "damage is still progressing"},
]
MIN_FACTOR = 0.30
_ops_lock = threading.Lock()  # OpenSees keeps global state: one model at a time


def _bad(msg: str, code: str = E.BAD_PARAMETER) -> E.InputValidationError:
    return E.InputValidationError(msg, code=code)


def strength_factor(fields: dict | None) -> tuple[float, list[dict]]:
    """Product of the strongest matching factor of each field (floored), and the rows that applied."""
    used, prod = [], 1.0
    for f in dict.fromkeys(r["field"] for r in STRENGTH_TABLE):
        rec = (fields or {}).get(f)
        if rec is None:
            continue
        best = None
        for r in STRENGTH_TABLE:
            if r["field"] == f and _matches(r, rec["value"]) and (best is None or r["factor"] < best["factor"]):
                best = r
        if best:
            prod *= best["factor"]
            used.append(
                {
                    "field": f,
                    "value": rec["value"],
                    "factor": best["factor"],
                    "why": best["why"],
                    "source": rec["source"],
                }
            )
    return max(prod, MIN_FACTOR), used


# ---------------------------------------------------------------------------------------------------------------------
def solve_beam(
    xs,
    E_mod: float,
    area: float,
    iy: float,
    iz: float,
    supports: list[tuple[float, str]],
    qz: list[float],
    qy: list[float],
    points: list[tuple[float, float, float]] | None = None,
) -> dict:
    """Linear static analysis of a straight beam along x with OpenSeesPy (elasticBeamColumn, 3-D).

    xs: sorted node positions (m). supports: (x, kind) with kind 'pin' (vertical and lateral), 'prop' (vertical only) or
    'fixed'. qz, qy: uniform load per element, N/m, positive = downward / towards +y. points: (x, Fz down N, Fy N).
    Returns nodal deflections, element-end moments and shears, and the vertical reaction at every support."""
    import openseespy.opensees as ops

    xs = np.asarray(xs, dtype=float)
    n = len(xs)
    if n < 2 or n > MAX_MESH + 1 or np.any(np.diff(xs) <= 1e-9) or len(qz) != n - 1 or len(qy) != n - 1:
        raise _bad("bad beam mesh")
    with _ops_lock:
        ops.wipe()
        try:
            ops.model("basic", "-ndm", 3, "-ndf", 6)
            for i, x in enumerate(xs):
                ops.node(i + 1, float(x), 0.0, 0.0)
            ops.geomTransf("Linear", 1, 0.0, 0.0, 1.0)
            Gm = E_mod / 2.4
            for i in range(n - 1):
                ops.element("elasticBeamColumn", i + 1, i + 1, i + 2, area, E_mod, Gm, max(iy, iz) * 0.5, iy, iz, 1)

            def nd(x):
                j = int(np.argmin(np.abs(xs - x)))
                if abs(xs[j] - x) > 1e-6:
                    raise _bad("support or load position is not a mesh node")
                return j + 1

            pinned = False
            for x, kind in supports:
                j = nd(x)
                if kind == "fixed":
                    ops.fix(j, 1, 1, 1, 1, 1, 1)
                elif kind == "pin":
                    ops.fix(j, 0 if pinned else 1, 1, 1, 0 if pinned else 1, 0, 0)
                    pinned = True
                else:
                    ops.fix(j, 0, 0, 1, 0, 0, 0)
            ops.timeSeries("Constant", 1)
            ops.pattern("Plain", 1, 1)
            for i in range(n - 1):
                if qz[i] or qy[i]:
                    ops.eleLoad("-ele", i + 1, "-type", "-beamUniform", float(qy[i]), float(-qz[i]))
            for x, fz, fy in points or []:
                ops.load(nd(x), 0.0, float(fy), float(-fz), 0.0, 0.0, 0.0)
            ops.system("BandGeneral")
            ops.numberer("RCM")
            ops.constraints("Plain")
            ops.integrator("LoadControl", 1.0)
            ops.algorithm("Linear")
            ops.analysis("Static")
            if ops.analyze(1) != 0:
                raise _bad("the beam model could not be solved (check the supports)", E.SCENE_TOO_LARGE)
            ops.reactions()
            defl = np.array([ops.nodeDisp(i + 1, 3) for i in range(n)])
            my = np.zeros(n)
            mz = np.zeros(n)
            vz = np.zeros(n)
            for i in range(n - 1):
                f = ops.eleResponse(i + 1, "localForce")
                for j, off in ((i, 0), (i + 1, 6)):
                    my[j] = max(my[j], abs(f[4 + off]))
                    mz[j] = max(mz[j], abs(f[5 + off]))
                    vz[j] = max(vz[j], abs(f[2 + off]))
            react = {float(x): float(ops.nodeReaction(nd(x), 3)) for x, _ in supports}
        finally:
            ops.wipe()
    return {"xs": xs, "defl": defl, "my": my, "mz": mz, "vz": vz, "react": react}


# ---------------------------------------------------------------------------------------------------------------------
def beam_from_element(scene: Scene, element_id: str) -> dict:
    """Describe an element as a beam: span axis, section, supports (elements under it) and the load resting on it."""
    els = {e.id: e for e in scene.elements}
    if element_id not in els:
        raise _bad(f"unknown element '{element_id}'")
    e = els[element_id]
    if e.material not in MATERIALS:
        raise _bad(f"no strength data for material '{e.material}'")
    lo, hi = e.vertices.min(axis=0), e.vertices.max(axis=0)
    ext = hi - lo
    if e.volume_m3 < 0.75 * float(np.prod(ext)):
        raise _bad(f"element '{element_id}' is not box-like enough to treat as a beam")
    ax = 0 if ext[0] >= ext[1] else 1
    other = 1 - ax
    L, b, d = float(ext[ax]), float(ext[other]), float(ext[2])
    if L < 0.5 or L > 30.0 or b < 0.05 or d < 0.03:
        raise _bad("element size is outside the range this beam model covers (0.5 to 30 m long)")
    sup, load = [], []
    for o in scene.elements:
        if o.id == e.id:
            continue
        olo, ohi = o.vertices.min(axis=0), o.vertices.max(axis=0)
        ov = [max(lo[k], olo[k]) < min(hi[k], ohi[k]) for k in (0, 1)]
        if not all(ov):
            continue
        a0, a1 = max(lo[ax], olo[ax]), min(hi[ax], ohi[ax])
        if abs(ohi[2] - lo[2]) <= SUPPORT_TOL_M:
            sup.append((0.5 * (a0 + a1) - lo[ax], o.id))
        elif abs(olo[2] - hi[2]) <= SUPPORT_TOL_M:
            load.append((a0 - lo[ax], a1 - lo[ax], o.mass_kg * G * 1.0, o.id))
    ground_support = abs(lo[2] - scene.ground_z) <= SUPPORT_TOL_M
    merged: list[tuple[float, list[str]]] = []
    for x, oid in sorted(sup):
        if merged and abs(x - merged[-1][0]) < 0.1:
            merged[-1][1].append(oid)
        else:
            merged.append((x, [oid]))
    if ground_support:
        raise _bad(f"element '{element_id}' rests on the ground: there is no span to shore")
    if not merged:
        raise _bad(f"element '{element_id}' has nothing under it: no supports found")
    return {
        "id": e.id,
        "material": e.material,
        "axis": "xy"[ax],
        "length_m": L,
        "width_m": b,
        "depth_m": d,
        "origin": [float(lo[0]), float(lo[1]), float(lo[2])],
        "centre_other": float(0.5 * (lo[other] + hi[other])),
        "bottom_z": float(lo[2]),
        "ground_z": float(scene.ground_z),
        "density": MATERIAL_DENSITY[e.material],
        "supports": [{"x": x, "elements": ids} for x, ids in merged],
        "loads": [{"x0": a, "x1": c, "weight_n": w, "id": i} for a, c, w, i in load],
    }


def _mesh(beam: dict, extra: list[float]) -> np.ndarray:
    L = beam["length_m"]
    pts = {0.0, L, *[s["x"] for s in beam["supports"]], *extra}
    for ld in beam["loads"]:
        pts.update({max(0.0, ld["x0"]), min(L, ld["x1"])})
    base = sorted(round(p, 6) for p in pts if 0.0 <= p <= L)
    out = [base[0]]
    step = max(L / 40.0, 0.05)
    for a, c in zip(base, base[1:], strict=False):
        if c - a < 1e-6:
            continue
        k = max(1, int(math.ceil((c - a) / step)))
        out.extend(a + (c - a) * np.arange(1, k + 1) / k)
    return np.array(out)


def prop_capacity(height_m: float) -> dict:
    od, t = PROP["od_m"], PROP["wall_m"]
    idm = od - 2 * t
    area = math.pi / 4 * (od**2 - idm**2)
    inertia = math.pi / 64 * (od**4 - idm**4)
    p_euler = math.pi**2 * PROP["E"] * inertia / height_m**2  # pinned-pinned, K = 1
    p_yield = PROP["fy"] * area
    return {"euler_n": p_euler, "yield_n": p_yield, "capacity_n": PROP["knockdown"] * min(p_euler, p_yield)}


def evaluate(
    beam: dict,
    cap_factor: float,
    props_x: list[float],
    rescuer_kg: float = RESCUER_KG_DEFAULT,
    aftershock: float = AFTERSHOCK_FRAC_DEFAULT,
    deadline: float | None = None,
) -> dict:
    """Factor of Safety of the beam with props at props_x (distances along the span axis), worst rescuer position."""
    mat = MATERIALS[beam["material"]]
    L, b, d = beam["length_m"], beam["width_m"], beam["depth_m"]
    area, iy, iz = b * d, b * d**3 / 12, d * b**3 / 12
    Ee = mat["E"] * cap_factor
    sup_x = [s["x"] for s in beam["supports"]]
    knots = sorted({0.0, L, *sup_x, *props_x})
    resc_pos = [0.5 * (a + c) for a, c in zip(knots, knots[1:], strict=False) if c - a > 0.2] + [0.0, L]
    resc_pos = [p for p in dict.fromkeys(round(p, 6) for p in resc_pos)]
    xs = _mesh(beam, [*props_x, *resc_pos])
    ne = len(xs) - 1
    mid = 0.5 * (xs[:-1] + xs[1:])
    q_self = beam["density"] * G * area
    qz = np.full(ne, q_self)
    for ld in beam["loads"]:
        span = max(ld["x1"] - ld["x0"], 1e-6)
        inside = (mid >= ld["x0"] - 1e-9) & (mid <= ld["x1"] + 1e-9)
        qz[inside] += ld["weight_n"] / span
    qy = aftershock * qz
    kinds = [(x, "pin") for x in sup_x]
    if len(sup_x) == 1:
        kinds = [(sup_x[0], "fixed")]  # a single support is taken as built in (stated assumption)
    kinds += [(x, "prop") for x in props_x]
    zb, zs = b * d * d / 6, d * b * b / 6
    m_cap_y, m_cap_z = mat["f_flex"] * cap_factor * zb, mat["f_flex"] * cap_factor * zs
    v_cap = mat["f_shear"] * cap_factor * area / 1.5
    hgt = beam["bottom_z"] - beam["ground_z"]
    pc = prop_capacity(max(hgt, PROP["min_h_m"]))
    n_across = max(1, math.ceil(b / PROP["across_spacing_m"]))
    line_cap = n_across * pc["capacity_n"]
    worst = None
    for rp in resc_pos:
        if deadline is not None and time.monotonic() > deadline:
            raise _bad("shoring search time budget exceeded", E.ANALYSIS_TIMEOUT)
        r = solve_beam(xs, Ee, area, iy, iz, kinds, list(qz), list(qy), [(rp, rescuer_kg * G, 0.0)])
        util = r["my"] / m_cap_y + r["mz"] / m_cap_z
        fos_b = 1.0 / max(float(util.max()), 1e-12)
        fos_s = v_cap / max(float(r["vz"].max()), 1e-9)
        prop_react = {x: r["react"][float(x)] for x in props_x}
        fos_p = min((line_cap / max(abs(v), 1e-9) for v in prop_react.values()), default=math.inf)
        checks = {"bending": fos_b, "shear": fos_s, "prop": fos_p}
        gov = min(checks, key=lambda k: checks[k])
        cand = {
            "fos": float(checks[gov]),
            "governing": gov,
            "checks": {k: (None if math.isinf(v) else float(v)) for k, v in checks.items()},
            "rescuer_at_m": float(rp),
            "max_deflection_m": float(np.abs(r["defl"]).max()),
            "prop_reactions_n": {f"{x:.3f}": float(v) for x, v in prop_react.items()},
            "support_reactions_n": {f"{x:.3f}": float(r["react"][float(x)]) for x in sup_x},
        }
        if worst is None or cand["fos"] < worst["fos"]:
            worst = cand
    assert worst is not None
    worst["capacities"] = {
        "bending_y_nm": m_cap_y,
        "bending_z_nm": m_cap_z,
        "shear_n": v_cap,
        "prop_line_n": line_cap,
        "prop_euler_n": pc["euler_n"],
        "prop_yield_n": pc["yield_n"],
        "props_across": n_across,
    }
    worst["range"] = {  # +-20 % on the beam material strength (props unchanged; stiffness unchanged)
        "low": float(
            min(
                worst["checks"]["bending"] * (1 - STRENGTH_RANGE),
                worst["checks"]["shear"] * (1 - STRENGTH_RANGE),
                worst["checks"]["prop"] or math.inf,
            )
        ),
        "high": float(
            min(
                worst["checks"]["bending"] * (1 + STRENGTH_RANGE),
                worst["checks"]["shear"] * (1 + STRENGTH_RANGE),
                worst["checks"]["prop"] or math.inf,
            )
        ),
    }
    return worst


def shore(
    scene: Scene,
    element_id: str,
    sheet_fields: dict | None = None,
    rescuer_kg: float = RESCUER_KG_DEFAULT,
    aftershock_frac: float = AFTERSHOCK_FRAC_DEFAULT,
    target: float = TARGET_FOS_DEFAULT,
    max_props: int = 6,
) -> dict:
    t0 = time.monotonic()
    deadline = t0 + TIME_BUDGET_S
    for name, v, lo, hi in (
        ("rescuer mass", rescuer_kg, 0.0, 400.0),
        ("aftershock fraction", aftershock_frac, 0.0, 0.5),
        ("target", target, 1.0, 5.0),
    ):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not (lo <= v <= hi):
            raise _bad(f"{name} must be between {lo} and {hi}")
    if isinstance(max_props, bool) or not isinstance(max_props, int) or not (0 <= max_props <= MAX_PROPS):
        raise _bad(f"max_props must be a whole number from 0 to {MAX_PROPS}")
    beam = beam_from_element(scene, element_id)
    cf, used = strength_factor(sheet_fields)
    if beam["bottom_z"] - beam["ground_z"] < PROP["min_h_m"]:
        raise _bad("the clearance under the element is below the shortest prop (0.3 m)")
    before = evaluate(beam, cf, [], rescuer_kg, aftershock_frac, deadline)
    props: list[float] = []
    cur = before
    history = [{"n_props": 0, "fos": before["fos"], "governing": before["governing"]}]
    sup_x = [s["x"] for s in beam["supports"]]
    L = beam["length_m"]
    knots = sorted({0.0, L, *sup_x})
    cands = sorted(
        {
            round(a + (c - a) * f, 3)
            for a, c in zip(knots, knots[1:], strict=False)
            if c - a > 0.8
            for f in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
        }
        | {round(x, 3) for x in (0.1 * L, 0.9 * L) if x < min(sup_x) - 0.4 or x > max(sup_x) + 0.4}
    )
    while cur["fos"] < target and len(props) < max_props:
        best = None
        for c in cands:
            if any(abs(c - p) < 0.3 for p in props) or any(abs(c - s) < 0.3 for s in sup_x):
                continue
            ev = evaluate(beam, cf, [*props, c], rescuer_kg, aftershock_frac, deadline)
            if best is None or ev["fos"] > best[1]["fos"]:
                best = (c, ev)
        if best is None or best[1]["fos"] <= cur["fos"] + 1e-9:
            break
        props.append(best[0])
        cur = best[1]
        history.append({"n_props": len(props), "fos": cur["fos"], "governing": cur["governing"]})
    props.sort()
    after = evaluate(beam, cf, props, rescuer_kg, aftershock_frac, deadline) if props else before
    reached = after["fos"] >= target
    ax = beam["axis"]
    hgt = beam["bottom_z"] - beam["ground_z"]
    pins = []
    for x in props:
        w = beam["origin"][0 if ax == "x" else 1] + x
        pos = [w, beam["centre_other"], beam["bottom_z"]] if ax == "x" else [beam["centre_other"], w, beam["bottom_z"]]
        pins.append(
            {
                "x_m": float(x),
                "position_m": [round(float(c), 3) for c in pos],
                "height_m": round(hgt, 3),
                "lines_across": after["capacities"]["props_across"],
                "load_n": round(after["prop_reactions_n"][f"{x:.3f}"], 1),
            }
        )
    if not props and reached:
        summary = (
            f"Factor of Safety {before['fos']:.2f} without props (governing: {before['governing']}); "
            f"the target {target:g} is met, no props suggested."
        )
    elif reached:
        summary = (
            f"{len(props)} prop line(s) raise the Factor of Safety from {before['fos']:.2f} to {after['fos']:.2f} "
            f"(governing: {after['governing']}); target {target:g} reached on this model."
        )
    else:
        summary = (
            f"Target {target:g} NOT reached: best found {after['fos']:.2f} with {len(props)} prop line(s) "
            f"(governing: {after['governing']}); before {before['fos']:.2f}. Do not rely on this; get an engineer."
        )
    return {
        "element_id": element_id,
        "reached_target": bool(reached),
        "target": target,
        "summary": summary,
        "before": before,
        "after": after,
        "props": pins,
        "search": history,
        "beam": {k: beam[k] for k in ("axis", "length_m", "width_m", "depth_m", "material", "supports", "loads")},
        "settings": {
            "rescuer_kg": rescuer_kg,
            "aftershock_fraction": aftershock_frac,
            "strength_factor": cf,
            "range": STRENGTH_RANGE,
            "prop": PROP,
            "materials": MATERIALS[beam["material"]],
            "review_status": REVIEW_STATUS,
            "damage_rows_applied": used,
            "definition": "FoS = capacity / demand, governing check (bending incl. lateral, shear, prop)",
        },
        "notice": NOTICE,
        "elapsed_s": round(time.monotonic() - t0, 3),
    }
