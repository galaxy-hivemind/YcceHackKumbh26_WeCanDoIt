"""Scene model for Part B (ITERATION_007).

Frame: the same as Part A: x = east, y = north, z = up, metres, the ground surface of the site at z = 0 and things below
it at z < 0. ``ground_z`` is the height of the *supporting* ground of this scene (for a collapsed basement it is
below 0).

Every element is a convex polyhedron given by its corner points. Validation is strict because scenes can come from a
file: finite numbers, size caps, convexity, no interpenetration beyond a small tolerance, nothing below the ground.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import ConvexHull, QhullError

from .. import errors as E

MAX_ELEMENTS = 500
MAX_VERTICES = 64
VALIDATE_BUDGET_S = 20.0  # wall-clock limit for checking one scene (overlap and contact LPs)
MAX_NEAR_PAIRS = 20000  # bounding-box-near pairs that need an exact check; above this the scene is refused (time cap)
MAX_ABS_POSITION_M = 100.0
MAX_EXTENT_M = 50.0
MIN_VOLUME_M3 = 1e-6
OVERLAP_TOL_M = (
    0.01  # radius of the largest ball inside the intersection of two elements; above this = interpenetration
)
CONTACT_TOL_M = 0.02  # elements closer than this (or ground within this) count as touching
KINDS = ("block", "beam", "slab", "column")
MATERIAL_DENSITY = {  # kg/m3, typical handbook values (engineering assumptions for display and later mass estimates)
    "concrete": 2400.0,
    "reinforced_concrete": 2500.0,
    "masonry": 1900.0,
    "steel": 7850.0,
    "timber": 600.0,
    "mixed": 2100.0,
}
_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_ELEMENT_KEYS = {"id", "kind", "material", "vertices"}
_SCENE_KEYS = {"name", "ground_z", "elements", "cavity", "victim_m", "truth", "case", "seed"}


def _bad(msg: str, code: str = E.BAD_SCENE) -> E.InputValidationError:
    return E.InputValidationError(msg, code=code)


def _num(x, what: str, lim: float = MAX_ABS_POSITION_M) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise _bad(f"{what} must be a finite number")
    try:
        f = float(x)  # a huge integer raises OverflowError here
    except OverflowError:
        raise _bad(f"{what} is outside +/-{lim:g} m") from None
    if not math.isfinite(f):
        raise _bad(f"{what} must be a finite number")
    if abs(f) > lim:
        raise _bad(f"{what} is outside +/-{lim:g} m")
    return f


def _vec3(v, what: str) -> tuple[float, float, float]:
    if not isinstance(v, (list, tuple)) or len(v) != 3:
        raise _bad(f"{what} must be [x, y, z]")
    return (_num(v[0], what), _num(v[1], what), _num(v[2], what))


@dataclass
class Element:
    id: str
    kind: str
    material: str
    vertices: np.ndarray  # (n, 3)
    volume_m3: float = 0.0
    mass_kg: float = 0.0
    centroid: np.ndarray = field(default_factory=lambda: np.zeros(3))
    _eq: np.ndarray | None = None  # hull half-spaces: n.x + d <= 0 inside (unit normals)

    @staticmethod
    def from_dict(d) -> Element:
        if not isinstance(d, dict):
            raise _bad("each element must be an object")
        extra = set(d) - _ELEMENT_KEYS
        if extra:
            raise _bad(f"unknown element field(s): {sorted(map(str, extra))[:3]}")
        eid = d.get("id")
        if not isinstance(eid, str) or not _ID_RE.match(eid):
            raise _bad("element id must be 1-64 characters from A-Z a-z 0-9 _ . -")
        kind, mat = d.get("kind", "block"), d.get("material", "concrete")
        if not isinstance(kind, str) or not isinstance(mat, str):
            raise _bad(f"element '{eid}': kind and material must be text")
        if kind not in KINDS:
            raise _bad(f"element '{eid}': kind must be one of {KINDS}")
        if mat not in MATERIAL_DENSITY:
            raise _bad(f"element '{eid}': material must be one of {sorted(MATERIAL_DENSITY)}")
        vs = d.get("vertices")
        if not isinstance(vs, list) or not (4 <= len(vs) <= MAX_VERTICES):
            raise _bad(f"element '{eid}': 4 to {MAX_VERTICES} vertices required")
        pts = np.array([_vec3(v, f"element '{eid}' vertex") for v in vs], dtype=float)
        return Element.build(eid, kind, mat, pts)

    @staticmethod
    def build(eid: str, kind: str, mat: str, pts: np.ndarray) -> Element:
        uniq = np.unique(np.round(pts, 9), axis=0)
        if len(uniq) != len(pts):
            raise _bad(f"element '{eid}': duplicate vertices")
        if np.ptp(pts, axis=0).max() > MAX_EXTENT_M:
            raise _bad(f"element '{eid}': larger than {MAX_EXTENT_M:g} m")
        try:
            hull = ConvexHull(pts)
        except QhullError as exc:
            raise _bad(f"element '{eid}': degenerate (flat or collinear) shape") from exc
        if len(hull.vertices) != len(pts):
            raise _bad(f"element '{eid}': not convex (every vertex must be a corner of the shape)")
        if hull.volume < MIN_VOLUME_M3:
            raise _bad(f"element '{eid}': volume below {MIN_VOLUME_M3:g} m3")
        e = Element(eid, kind, mat, pts)
        e.volume_m3 = float(hull.volume)
        e.mass_kg = MATERIAL_DENSITY[mat] * e.volume_m3
        e.centroid = _hull_centroid(pts, hull)
        e._eq = hull.equations.copy()
        return e

    @property
    def eq(self) -> np.ndarray:
        return self._eq  # type: ignore[return-value]

    def aabb(self) -> tuple[np.ndarray, np.ndarray]:
        return self.vertices.min(axis=0), self.vertices.max(axis=0)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "material": self.material,
            "vertices": [[round(float(c), 9) for c in v] for v in self.vertices],
        }


def _hull_centroid(pts: np.ndarray, hull: ConvexHull) -> np.ndarray:
    """Volume centroid of a convex polyhedron: sum of tetrahedra from an interior point."""
    c0 = pts.mean(axis=0)
    tot, acc = 0.0, np.zeros(3)
    for simplex in hull.simplices:
        a, b, c = pts[simplex]
        vol = abs(np.dot(a - c0, np.cross(b - c0, c - c0))) / 6.0
        acc += vol * (a + b + c + c0) / 4.0
        tot += vol
    return acc / tot


def box_vertices(centre, size) -> np.ndarray:
    cx, cy, cz = centre
    sx, sy, sz = (s / 2.0 for s in size)
    return np.array([[cx + dx * sx, cy + dy * sy, cz + dz * sz] for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)])


def _box_eq(lo, hi) -> np.ndarray:
    return ConvexHull(box_vertices((np.array(lo) + np.array(hi)) / 2, np.array(hi) - np.array(lo))).equations


def _overlap_radius(eq_a: np.ndarray, eq_b: np.ndarray) -> float:
    """Radius of the largest ball inside both convex sets (Chebyshev centre LP). 0 when they only touch or are apart."""
    eq = np.vstack([eq_a, eq_b])
    a = np.hstack([eq[:, :3], np.ones((len(eq), 1))])  # n.x + r <= -d (unit normals)
    res = linprog(c=[0, 0, 0, -1], A_ub=a, b_ub=-eq[:, 3], bounds=[(None, None)] * 3 + [(0, None)], method="highs")
    return float(-res.fun) if res.status == 0 and res.fun is not None else 0.0


def _touching(eq_a: np.ndarray, eq_b: np.ndarray, tol: float) -> bool:
    """True when the two convex sets, each grown by ``tol``, share a point (feasibility LP)."""
    eq = np.vstack([eq_a, eq_b])
    res = linprog(c=[0, 0, 0], A_ub=eq[:, :3], b_ub=-eq[:, 3] + tol, bounds=[(None, None)] * 3, method="highs")
    return res.status == 0


def _boxes_near(a: Element, b: Element, tol: float) -> bool:
    (alo, ahi), (blo, bhi) = a.aabb(), b.aabb()
    return bool(np.all(alo <= bhi + tol) and np.all(blo <= ahi + tol))


@dataclass
class Scene:
    name: str
    ground_z: float
    elements: list[Element]
    cavity: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None
    victim_m: tuple[float, float, float] | None = None
    truth: dict | None = None  # designated truth for generated test cases only
    case: str | None = None
    seed: int | None = None

    # ---- construction -------------------------------------------------------------------------------------------
    @staticmethod
    def from_dict(d, allow_truth: bool = False) -> Scene:
        """``allow_truth`` is for the generator and tests only: truth in an uploaded file is refused."""
        if not isinstance(d, dict):
            raise _bad("scene must be a JSON object")
        extra = set(d) - _SCENE_KEYS
        if extra:
            raise _bad(f"unknown scene field(s): {sorted(map(str, extra))[:3]}")
        els = d.get("elements")
        if not isinstance(els, list) or not els:
            raise _bad("scene needs a non-empty 'elements' list")
        if len(els) > MAX_ELEMENTS:
            raise _bad(f"more than {MAX_ELEMENTS} elements", E.SCENE_TOO_LARGE)
        name = d.get("name", "scene")
        if not isinstance(name, str) or not (1 <= len(name) <= 80) or any(ord(c) < 32 for c in name):
            raise _bad("name must be 1-80 printable characters")
        seed = d.get("seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not (0 <= seed < 2**31)):
            raise _bad("seed must be an integer 0..2^31-1")
        case = d.get("case")
        if case is not None and (not isinstance(case, str) or len(case) > 40):
            raise _bad("case must be a short string")
        sc = Scene(
            name=name,
            ground_z=_num(d.get("ground_z", 0.0), "ground_z"),
            elements=[Element.from_dict(e) for e in els],
            case=case,
            seed=seed,
        )
        cav = d.get("cavity")
        if cav is not None:
            if not isinstance(cav, dict) or set(cav) != {"min", "max"}:
                raise _bad("cavity must be {min:[x,y,z], max:[x,y,z]}")
            lo, hi = _vec3(cav["min"], "cavity.min"), _vec3(cav["max"], "cavity.max")
            if not all(l < h for l, h in zip(lo, hi, strict=False)):
                raise _bad("cavity min must be below max on every axis")
            sc.cavity = (lo, hi)
        if d.get("victim_m") is not None:
            sc.victim_m = _vec3(d["victim_m"], "victim_m")
        if d.get("truth") is not None:
            if not allow_truth:
                raise _bad("'truth' is produced only by the built-in generator and is not accepted in a scene file")
            sc.truth = _check_truth(d["truth"], {e.id for e in sc.elements})
        sc.validate()
        return sc

    def to_dict(self) -> dict:
        out: dict = {"name": self.name, "ground_z": self.ground_z, "elements": [e.to_dict() for e in self.elements]}
        if self.cavity:
            out["cavity"] = {"min": list(self.cavity[0]), "max": list(self.cavity[1])}
        if self.victim_m:
            out["victim_m"] = list(self.victim_m)
        if self.truth is not None:
            out["truth"] = self.truth
        if self.case:
            out["case"] = self.case
        if self.seed is not None:
            out["seed"] = self.seed
        return out

    def content_hash(self) -> str:
        blob = json.dumps(_round(self.to_dict()), sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(blob).hexdigest()

    # ---- validation ---------------------------------------------------------------------------------------------
    def element(self, eid: str) -> Element:
        for e in self.elements:
            if e.id == eid:
                return e
        raise KeyError(eid)

    def _tick(self) -> None:
        dl = self.__dict__.get("_deadline")
        if dl is not None and time.monotonic() > dl:
            raise _bad(f"scene is too complex to check within {VALIDATE_BUDGET_S:g} s", E.SCENE_TOO_LARGE)

    def validate(self) -> list[str]:
        """Raise a typed error for an invalid scene; return non-fatal warnings (strings). Checked once, then cached."""
        if "_warnings" in self.__dict__:
            return list(self.__dict__["_warnings"])
        self._deadline = time.monotonic() + VALIDATE_BUDGET_S
        try:
            warnings = self._validate()
        finally:
            self._deadline = None
        self._warnings = warnings
        return list(warnings)

    def _validate(self) -> list[str]:
        ids = [e.id for e in self.elements]
        if len(set(ids)) != len(ids):
            raise _bad("duplicate element ids")
        for e in self.elements:
            if e.vertices[:, 2].min() < self.ground_z - CONTACT_TOL_M:
                raise _bad(f"element '{e.id}' is below the ground (z < {self.ground_z:g} m)")
        bad = []
        pairs = self.near_pairs(0.0)
        for i, j in pairs:
            self._tick()
            a, b = self.elements[i], self.elements[j]
            if _overlap_radius(a.eq, b.eq) > OVERLAP_TOL_M:
                bad.append(f"'{a.id}' and '{b.id}'")
                if len(bad) > 5:
                    break
        if bad:
            raise _bad(f"elements interpenetrate: {', '.join(bad[:5])}{' ...' if len(bad) > 5 else ''}")
        warnings: list[str] = []
        if self.cavity:
            ceq = _box_eq(*self.cavity)
            hit = [e.id for e in self.elements if _overlap_radius(e.eq, ceq) > OVERLAP_TOL_M]
            if hit:
                raise _bad(f"the cavity overlaps element(s): {', '.join(hit[:5])}")
        if self.victim_m:
            p = np.array(self.victim_m)
            inside = [e.id for e in self.elements if np.all(e.eq[:, :3] @ p + e.eq[:, 3] < -1e-9)]
            if inside:
                raise _bad(f"the victim position is inside element '{inside[0]}'")
            if self.cavity and not all(l <= c <= h for c, l, h in zip(p, *self.cavity, strict=False)):
                warnings.append("The victim position is outside the cavity volume.")
        sup = self.supported_ids()
        for e in self.elements:
            if e.id not in sup:
                warnings.append(
                    f"Element '{e.id}' has no contact path to the ground (it may be hanging or the scene incomplete)."
                )
        return warnings

    # ---- contacts -----------------------------------------------------------------------------------------------
    def near_pairs(self, tol: float) -> list[tuple[int, int]]:
        """Index pairs whose bounding boxes are within ``tol``; raises if there are too many to check exactly."""
        out: list[tuple[int, int]] = []
        n = len(self.elements)
        for i in range(n):
            for j in range(i + 1, n):
                if _boxes_near(self.elements[i], self.elements[j], tol):
                    out.append((i, j))
                    if len(out) > MAX_NEAR_PAIRS:
                        raise _bad(f"too many nearby element pairs (more than {MAX_NEAR_PAIRS})", E.SCENE_TOO_LARGE)
        return out

    def contacts(self, tol: float = CONTACT_TOL_M) -> list[tuple[int, int]]:
        """Touching pairs (i, j) by element index; j = -1 is ground contact. Cached (scenes do not change)."""
        key = round(tol, 9)
        cache = self.__dict__.setdefault("_contacts_cache", {})
        if key not in cache:
            out: list[tuple[int, int]] = []
            for i, e in enumerate(self.elements):
                if e.vertices[:, 2].min() <= self.ground_z + tol:
                    out.append((i, -1))
            for i, j in self.near_pairs(tol):
                self._tick()
                if _touching(self.elements[i].eq, self.elements[j].eq, tol):
                    out.append((i, j))
            out.sort(key=lambda p: (p[0], p[1]))
            cache[key] = out
        return list(cache[key])

    def supported_ids(self) -> set[str]:
        """Elements connected to the ground through a chain of contacts."""
        cs = self.contacts()
        reach = {i for i, j in cs if j == -1}
        changed = True
        while changed:
            changed = False
            for i, j in cs:
                if j >= 0 and ((i in reach) != (j in reach)):
                    reach |= {i, j}
                    changed = True
        return {self.elements[i].id for i in reach}

    def summary(self) -> dict:
        lo = np.min([e.vertices.min(axis=0) for e in self.elements], axis=0)
        hi = np.max([e.vertices.max(axis=0) for e in self.elements], axis=0)
        kinds: dict[str, int] = {}
        for e in self.elements:
            kinds[e.kind] = kinds.get(e.kind, 0) + 1
        return {
            "name": self.name,
            "case": self.case,
            "seed": self.seed,
            "n_elements": len(self.elements),
            "kinds": kinds,
            "total_mass_kg": round(sum(e.mass_kg for e in self.elements), 1),
            "ground_z": self.ground_z,
            "bbox_min_m": [round(float(v), 3) for v in lo],
            "bbox_max_m": [round(float(v), 3) for v in hi],
            "cavity": None if not self.cavity else {"min": list(self.cavity[0]), "max": list(self.cavity[1])},
            "victim_m": None if not self.victim_m else list(self.victim_m),
            "n_contacts": len(self.contacts()),
            "hash": self.content_hash(),
            "has_truth": self.truth is not None,
        }


def _round(o):
    if isinstance(o, float):
        return round(o, 6)
    if isinstance(o, dict):
        return {k: _round(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v) for v in o]
    return o


def _check_truth(t, ids: set[str]) -> dict:
    if not isinstance(t, dict) or not set(t) <= {
        "critical",
        "non_critical",
        "keystone_of_interest",
        "basis",
        "assumptions",
    }:
        raise _bad("truth has unexpected fields")
    crit, non = t.get("critical", []), t.get("non_critical", [])
    for lst, nm in ((crit, "critical"), (non, "non_critical")):
        if not isinstance(lst, list) or not all(isinstance(x, str) and x in ids for x in lst):
            raise _bad(f"truth.{nm} must list existing element ids")
    if set(crit) & set(non):
        raise _bad("truth.critical and truth.non_critical overlap")
    k = t.get("keystone_of_interest")
    if k is not None and (not isinstance(k, str) or k not in ids):
        raise _bad("truth.keystone_of_interest is not an element id")
    if not isinstance(t.get("basis", ""), str) or len(t.get("basis", "")) > 500:
        raise _bad("truth.basis must be text up to 500 characters")
    return {
        "critical": list(crit),
        "non_critical": list(non),
        "keystone_of_interest": k,
        "basis": t.get("basis", ""),
        "assumptions": _check_assumptions(t.get("assumptions", {})),
    }


def _check_assumptions(a) -> dict:
    """Small flat dict of text/number/bool values only (it is echoed in API responses)."""
    if not isinstance(a, dict) or len(a) > 10:
        raise _bad("truth.assumptions must be an object with at most 10 entries")
    out = {}
    for k, v in a.items():
        if not isinstance(k, str) or len(k) > 40 or isinstance(v, (dict, list)) or v is None:
            raise _bad("truth.assumptions entries must be short names with text, number or true/false values")
        if isinstance(v, str) and len(v) > 200:
            raise _bad("truth.assumptions text is limited to 200 characters")
        if isinstance(v, float) and not math.isfinite(v):
            raise _bad("truth.assumptions numbers must be finite")
        out[k] = v
    return out
