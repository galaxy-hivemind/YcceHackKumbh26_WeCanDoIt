"""Shoring placement and Factor of Safety under a rescuer load (ITERATION_011). Screening estimate only.

!!! Every strength, stiffness and prop value below is an ENGINEERING ASSUMPTION chosen conservatively by the developers.
None comes from a design code or a test programme and none has been reviewed by a civil engineer (status: UNREVIEWED).

A box-like element (slab, lintel, beam) is treated as a one-way beam along its longer horizontal axis, supported where
other elements touch its underside, loaded by its own weight, the weight of whatever rests on it, a rescuer point load
and a lateral aftershock load. The beam is solved with an OpenSeesPy elastic beam-column model. Factor of Safety =
capacity / demand for the governing check (bending incl. lateral, shear, prop capacity). Props are placed by
a greedy search. Not modelled: wall stability (only a bearing check), connections, punching, dynamics, soil, load
spreading across the width (the beam is a 1 m wide strip). Props are installed snug AFTER the dead load is on the
beam, so they carry only the later loads (rescuer, aftershock). Never a certificate.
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
    "not reviewed by a civil engineer. It checks the beam (a 1 m strip) and the bearing under it only: wall stability, "
    "connections, load from upper storeys beyond what rests on the beam, and ground are NOT checked. Props are "
    "assumed snug after the dead load. A Factor of Safety here is not an engineering approval; lower risk, not safe."
)
MAX_PROPS = 8
MAX_MESH = 160
TIME_BUDGET_S = 20.0
TARGET_FOS_DEFAULT = 2.0
RESCUER_KG_DEFAULT = 200.0
AFTERSHOCK_FRAC_DEFAULT = 0.10  # lateral load as a fraction of the beam's vertical load (assumption)
STRENGTH_RANGE = 0.20  # +- 20 % on material strength
STRIP_WIDTH_M = 1.0  # analysis strip: the rescuer load is not spread over a wide slab
UPLIFT_TOL = 1e-6  # reactions below -UPLIFT_TOL x total load count as tension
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
# bearing strength of the supporting element (Pa), assumptions, unreviewed; wall stability is NOT checked
BEARING = {
    "concrete": 10e6,
    "reinforced_concrete": 15e6,
    "masonry": 2.0e6,
    "steel": 150e6,
    "timber": 4.0e6,
    "mixed": 2.0e6,
}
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
    stage2: dict | None = None,
) -> dict:
    """Linear static analysis of a straight beam along x with OpenSeesPy (elasticBeamColumn, 3-D).

    xs: sorted node positions (m). supports: (x, kind) with kind 'pin' (vertical and lateral), 'prop' (vertical only) or
    'fixed'. qz, qy: uniform load per element, N/m, positive = downward / towards +y. points: (x, Fz down N, Fy N).
    stage2 (optional): {'props': [x], 'qz': [...], 'qy': [...], 'points': [...]}. After the first load case is applied
    the props are fixed at their current deflection (installed snug) and the second case is added, so the props carry
    only the second case. Returns nodal deflections, element-end moments and shears, and the vertical reactions."""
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
            if stage2:
                ops.loadConst("-time", 0.0)
                for x in stage2.get("props", []):
                    ops.fix(nd(x), 0, 0, 1, 0, 0, 0)
                ops.timeSeries("Constant", 2)
                ops.pattern("Plain", 2, 2)
                q2z, q2y = stage2.get("qz", [0.0] * (n - 1)), stage2.get("qy", [0.0] * (n - 1))
                for i in range(n - 1):
                    if q2z[i] or q2y[i]:
                        ops.eleLoad("-ele", i + 1, "-type", "-beamUniform", float(q2y[i]), float(-q2z[i]))
                for x, fz, fy in stage2.get("points", []):
                    ops.load(nd(x), 0.0, float(fy), float(-fz), 0.0, 0.0, 0.0)
                if ops.analyze(1) != 0:
                    raise _bad("the beam model could not be solved with the props", E.SCENE_TOO_LARGE)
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
            rx = [x for x, _ in supports] + list(stage2.get("props", []) if stage2 else [])
            react = {float(x): float(ops.nodeReaction(nd(x), 3)) for x in rx}
        finally:
            ops.wipe()
    if not (
        np.all(np.isfinite(defl))
        and np.all(np.isfinite(my))
        and np.all(np.isfinite(vz))
        and all(map(math.isfinite, react.values()))
    ):
        raise _bad("the beam model returned non-finite results", E.SCENE_TOO_LARGE)
    return {"xs": xs, "defl": defl, "my": my, "mz": mz, "vz": vz, "react": react}


# ---------------------------------------------------------------------------------------------------------------------
def _supports_for_axis(scene: Scene, e, lo, hi, ax: int):
    sup = []
    for o in scene.elements:
        if o.id == e.id:
            continue
        olo, ohi = o.vertices.min(axis=0), o.vertices.max(axis=0)
        if not all(max(lo[k], olo[k]) < min(hi[k], ohi[k]) for k in (0, 1)):
            continue
        if abs(ohi[2] - lo[2]) <= SUPPORT_TOL_M:
            a0, a1 = max(lo[ax], olo[ax]), min(hi[ax], ohi[ax])
            sup.append((0.5 * (a0 + a1) - lo[ax], o.id, float(a1 - a0), o.material))
    merged: list[dict] = []
    for x, oid, ln, mat in sorted(sup):
        if merged and abs(x - merged[-1]["x"]) < 0.1:
            merged[-1]["elements"].append(oid)
            merged[-1]["contact_len_m"] += ln
            merged[-1]["materials"].append(mat)
        else:
            merged.append({"x": x, "elements": [oid], "contact_len_m": ln, "materials": [mat]})
    return merged


def _load_above(scene: Scene, top_z: float, lo, hi, ax: int, seen: set[str], depth: int = 0) -> list[dict]:
    """Elements resting on a surface at top_z over the footprint lo..hi, and (transitively) what rests on them."""
    out = []
    for o in scene.elements:
        if o.id in seen:
            continue
        olo, ohi = o.vertices.min(axis=0), o.vertices.max(axis=0)
        if abs(olo[2] - top_z) > SUPPORT_TOL_M or not all(max(lo[k], olo[k]) < min(hi[k], ohi[k]) for k in (0, 1)):
            continue
        seen.add(o.id)
        a0, a1 = max(lo[ax], olo[ax]), min(hi[ax], ohi[ax])
        out.append({"x0": a0 - lo[ax], "x1": a1 - lo[ax], "weight_n": o.mass_kg * G, "id": o.id})
        if depth < 6:
            out += _load_above(scene, float(ohi[2]), np.maximum(lo, olo), np.minimum(hi, ohi), ax, seen, depth + 1)
    return out


def beam_from_element(scene: Scene, element_id: str) -> dict:
    """Describe an element as a beam. The span axis is the horizontal axis along which the supports under it are spread
    (the longer extent if both or neither are); supports are the elements under it; load is what rests on it."""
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
    if abs(lo[2] - scene.ground_z) <= SUPPORT_TOL_M:
        raise _bad(f"element '{element_id}' rests on the ground: there is no span to shore")
    best = None
    for ax in (0, 1):
        sup = _supports_for_axis(scene, e, lo, hi, ax)
        spread = (max(s["x"] for s in sup) - min(s["x"] for s in sup)) if sup else 0.0
        key = (spread, float(ext[ax]))
        if best is None or key > best[0]:
            best = (key, ax, sup)
    _, ax, sup = best  # type: ignore[misc]
    if not sup:
        raise _bad(f"element '{element_id}' has nothing under it: no supports found")
    if len(sup) < 2:
        raise _bad(f"element '{element_id}' has a single support: this beam model needs at least two (no cantilevers)")
    other = 1 - ax
    L, b, d = float(ext[ax]), float(ext[other]), float(ext[2])
    if L < 0.5 or L > 30.0 or b < 0.05 or d < 0.03:
        raise _bad("element size is outside the range this beam model covers (0.5 to 30 m long)")
    load = _load_above(scene, float(hi[2]), lo, hi, ax, {e.id})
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
        "supports": sup,
        "loads": load,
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
    if len(out) > MAX_MESH + 1:
        raise _bad("too many supports, props or loads to model as one beam")
    return np.array(out)


def prop_capacity(height_m: float) -> dict:
    od, t = PROP["od_m"], PROP["wall_m"]
    idm = od - 2 * t
    area = math.pi / 4 * (od**2 - idm**2)
    inertia = math.pi / 64 * (od**4 - idm**4)
    p_euler = math.pi**2 * PROP["E"] * inertia / height_m**2  # pinned-pinned, K = 1
    p_yield = PROP["fy"] * area
    return {"euler_n": p_euler, "yield_n": p_yield, "capacity_n": PROP["knockdown"] * min(p_euler, p_yield)}


def _rescuer_positions(beam: dict, props_x: list[float]) -> list[float]:
    L = beam["length_m"]
    sup_x = [s["x"] for s in beam["supports"]]
    knots = sorted({0.0, L, *sup_x, *props_x})
    pos = set(knots)
    for a, c in zip(knots, knots[1:], strict=False):
        pos.update({a + (c - a) * f for f in (0.25, 0.5, 0.75)})
    for k in [*sup_x, *props_x]:  # right beside every support and prop
        pos.update({k - 0.15, k + 0.15})
    return sorted(round(p, 6) for p in pos if -1e-9 <= p <= L + 1e-9)


def evaluate(
    beam: dict,
    cap_factor: float,
    props_x: list[float],
    rescuer_kg: float = RESCUER_KG_DEFAULT,
    aftershock: float = AFTERSHOCK_FRAC_DEFAULT,
    deadline: float | None = None,
) -> dict:
    """Factor of Safety of a 1 m strip of the beam with props at props_x, worst rescuer position.

    Stage 1: self weight and what rests on the beam, on the supports only. Stage 2: props installed snug, then the
    rescuer point load and the lateral aftershock load (a fraction of the vertical dead load) are added."""
    mat = MATERIALS[beam["material"]]
    d = beam["depth_m"]
    b = min(beam["width_m"], STRIP_WIDTH_M)
    scale = b / beam["width_m"]
    area, iy, iz = b * d, b * d**3 / 12, d * b**3 / 12
    Ee = mat["E"] * cap_factor
    sup_x = [s["x"] for s in beam["supports"]]
    resc_pos = _rescuer_positions(beam, props_x)
    xs = _mesh(beam, [*props_x, *resc_pos])
    ne = len(xs) - 1
    mid = 0.5 * (xs[:-1] + xs[1:])
    qz = np.full(ne, beam["density"] * G * area)
    for ld in beam["loads"]:
        span = max(ld["x1"] - ld["x0"], 1e-6)
        inside = (mid >= ld["x0"] - 1e-9) & (mid <= ld["x1"] + 1e-9)
        qz[inside] += scale * ld["weight_n"] / span
    qy = aftershock * qz
    zb, zs = b * d * d / 6, d * b * b / 6
    m_cap_y, m_cap_z = mat["f_flex"] * cap_factor * zb, mat["f_flex"] * cap_factor * zs
    v_cap = mat["f_shear"] * cap_factor * area / 1.5
    hgt = beam["bottom_z"] - beam["ground_z"]
    pc = prop_capacity(max(hgt, PROP["min_h_m"]))
    line_cap = pc["capacity_n"]  # one prop per strip (props every STRIP_WIDTH_M across the width)
    total_dead = float(np.sum(qz * np.diff(xs)))
    worst = None
    agg: dict[str, float] = {}
    for rp in resc_pos:
        if deadline is not None and time.monotonic() > deadline:
            raise _bad("shoring search time budget exceeded", E.ANALYSIS_TIMEOUT)
        act_p, act_s, lifted = list(props_x), list(sup_x), []
        r = None
        tol = UPLIFT_TOL * max(total_dead, 1.0)
        for _ in range(8):  # unilateral contact: a prop or wall that would have to pull the beam down is left out
            r = solve_beam(
                xs,
                Ee,
                area,
                iy,
                iz,
                [(x, "pin") for x in act_s],
                list(qz),
                [0.0] * ne,
                None,
                stage2={"props": act_p, "qz": [0.0] * ne, "qy": list(qy), "points": [(rp, rescuer_kg * G, 0.0)]},
            )
            neg_p = [x for x in act_p if r["react"][float(x)] < -tol]
            neg_s = [x for x in act_s if r["react"][float(x)] < -tol]
            if neg_p:
                act_p = [x for x in act_p if x not in neg_p]
            elif neg_s and len(act_s) - len(neg_s) >= 2:
                lifted += neg_s
                act_s = [x for x in act_s if x not in neg_s]
            else:
                break
        failed_uplift = any(r["react"][float(x)] < -tol for x in act_s)  # fewer than two supports could hold the beam
        util = r["my"] / m_cap_y + r["mz"] / m_cap_z
        fos_b = 1.0 / max(float(util.max()), 1e-12)
        fos_s = v_cap / max(float(r["vz"].max()), 1e-9)
        prop_react = {x: r["react"][float(x)] for x in act_p}
        fos_p = min((line_cap / max(v, 1e-9) for v in prop_react.values()), default=math.inf)
        sup_react = {x: r["react"][float(x)] for x in act_s}
        fos_sup = math.inf
        for s in beam["supports"]:
            if s["x"] not in sup_react:
                continue
            bearing = min(BEARING[m] for m in s["materials"])
            fos_sup = min(fos_sup, bearing * s["contact_len_m"] * b / max(sup_react[s["x"]], 1e-9))
        uplift = failed_uplift
        checks = {"bending": fos_b, "shear": fos_s, "prop": fos_p, "support_bearing": 0.0 if failed_uplift else fos_sup}
        gov = min(checks, key=lambda k: checks[k])
        cand = {
            "fos": float(checks[gov]),
            "governing": gov,
            "checks": {k: (None if math.isinf(v) else float(v)) for k, v in checks.items()},
            "rescuer_at_m": float(rp),
            "max_deflection_m": float(np.abs(r["defl"]).max()),
            "prop_reactions_n": {f"{x:.3f}": float(v) for x, v in prop_react.items()},
            "support_reactions_n": {f"{x:.3f}": float(v) for x, v in sup_react.items()},
            "uplift": bool(uplift),
            "lifted_off_supports_m": [round(float(x), 3) for x in lifted],
            "props_in_contact_m": [round(float(x), 3) for x in act_p],
        }
        if not math.isfinite(cand["fos"]):
            raise _bad("non-finite Factor of Safety", E.SCENE_TOO_LARGE)
        for k, v in checks.items():  # each check at its own worst rescuer position
            agg[k] = min(agg.get(k, math.inf), v)
        if worst is None or cand["fos"] < worst["fos"]:
            worst = cand
    assert worst is not None
    gov_all = min(agg, key=lambda k: agg[k])
    worst["checks"] = {k: (None if math.isinf(v) else float(v)) for k, v in agg.items()}
    worst["governing"] = gov_all
    worst["fos"] = float(agg[gov_all])
    worst["capacities"] = {
        "bending_y_nm": m_cap_y,
        "bending_z_nm": m_cap_z,
        "shear_n": v_cap,
        "prop_one_n": line_cap,
        "prop_euler_n": pc["euler_n"],
        "prop_yield_n": pc["yield_n"],
        "strip_width_m": b,
        "props_across_full_width": max(1, math.ceil(beam["width_m"] / STRIP_WIDTH_M)),
    }
    cs = worst["checks"]
    inf = math.inf
    worst["range"] = {  # material-strength sensitivity of the beam only (+-20 %); props, loads and supports not varied
        "low": float(
            min(
                cs["bending"] * (1 - STRENGTH_RANGE),
                cs["shear"] * (1 - STRENGTH_RANGE),
                cs["prop"] if cs["prop"] is not None else inf,
                cs["support_bearing"] if cs["support_bearing"] is not None else inf,
            )
        ),
        "high": float(
            min(
                cs["bending"] * (1 + STRENGTH_RANGE),
                cs["shear"] * (1 + STRENGTH_RANGE),
                cs["prop"] if cs["prop"] is not None else inf,
                cs["support_bearing"] if cs["support_bearing"] is not None else inf,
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
    support_risk: dict[str, float] | None = None,
) -> dict:
    t0 = time.monotonic()
    deadline = t0 + TIME_BUDGET_S
    for name, v, lo, hi in (
        ("rescuer mass", rescuer_kg, 0.0, 400.0),
        ("aftershock fraction", aftershock_frac, 0.0, 0.5),
        ("target", target, 1.2, 5.0),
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
                "lines_across": after["capacities"]["props_across_full_width"],
                "load_n": round(after["prop_reactions_n"][f"{x:.3f}"], 1),
            }
        )
    warnings = []
    if before["checks"]["bending"] is not None and before["fos"] < 1.0:
        warnings.append(
            "The model gives a Factor of Safety below 1 for the beam as it stands: it should already have failed. "
            "Check the inputs and assumptions; props installed snug cannot undo existing overstress."
        )
    flagged = sorted({i for s in beam["supports"] for i in s["elements"] if (support_risk or {}).get(i, 0.0) >= 0.2})
    if flagged:
        warnings.append(
            f"Supporting element(s) flagged as possible keystones by the stability analysis: {', '.join(flagged)}. "
            "The beam result assumes they hold."
        )
    if after["uplift"] or before["uplift"]:
        warnings.append("The beam would have to be held down by a support (tension): treated as failing.")
    if after["lifted_off_supports_m"]:
        warnings.append(
            "At the worst rescuer position the beam lifts off a support; it was analysed without that support."
        )
    warnings.append(
        "Beam only: wall stability, connections and the ground are NOT checked; "
        "props are assumed snug after the dead load."
    )
    lead = "Beam only: "
    if not props and reached:
        summary = (
            f"{lead}Factor of Safety {before['fos']:.2f} without props (governing: {before['governing']}); "
            f"the target {target:g} is met for the beam, no props suggested."
        )
    elif reached:
        summary = (
            f"{lead}{len(props)} prop line(s) raise the Factor of Safety from "
            f"{before['fos']:.2f} to {after['fos']:.2f} "
            f"(governing: {after['governing']}); target {target:g} reached for the beam on this model."
        )
    else:
        summary = (
            f"{lead}target {target:g} NOT reached: best found {after['fos']:.2f} with {len(props)} prop line(s) "
            f"(governing: {after['governing']}); before {before['fos']:.2f}. Do not rely on this; get an engineer."
        )
    return {
        "element_id": element_id,
        "reached_target": bool(reached),
        "target": target,
        "summary": summary,
        "warnings": warnings,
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
            "range_meaning": "material-strength sensitivity of the beam only; loads, props and supports are not varied",
            "strip_width_m": min(beam["width_m"], STRIP_WIDTH_M),
            "props_installed": "snug, after the dead load",
            "prop": PROP,
            "materials": MATERIALS[beam["material"]],
            "review_status": REVIEW_STATUS,
            "damage_rows_applied": used,
            "definition": "FoS = capacity / demand, governing check (bending incl. lateral, shear, prop, bearing)",
        },
        "notice": NOTICE,
        "elapsed_s": round(time.monotonic() - t0, 3),
    }
