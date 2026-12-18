"""Cavity map and route ranking (ITERATION_009). Screening estimate, simulated or entered scenes, decision support only.

Pipeline: scene -> occupancy grid (blocks, ground, void) -> walkable cells (floor below, crawl clearance) ->
hand-written A* from the victim zone to any open entry of the cavity (searching outward serves every entry at once) ->
up to K distinct routes (earlier routes are penalised, near-duplicates rejected) -> score and reason per route.

Not claimed: a 3-D map from ordinary photos; removing blocks to dig a route (routes use existing void only); any
engineering approval. A route is "lower risk", never "safe".
"""

from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass

import numpy as np

from .. import errors as E
from .scene import Scene

NOTICE = (
    "Routes are a screening estimate from a simulated or entered scene: lower risk, not safe. Not an engineering "
    "approval. The void map comes from the scene model, not from photographs."
)
DEFAULT_VOXEL_M = 0.1
MAX_VOXELS = 400_000
MIN_VOXEL_M, MAX_VOXEL_M = 0.05, 0.5
DEFAULT_WIDTH_M, DEFAULT_HEIGHT_M = 0.6, 0.5  # assumption for a crawling rescuer, not from a protocol
DEFAULT_RETREAT_WIDTH_M = 0.8  # backing out while moving a casualty needs more room (assumption)
EXPOSURE_MARGIN_M = 0.4  # keystone influence distance (assumption)
EXPOSURE_REF_M = 1.0  # one metre travelled at full exposure scores 1
LENGTH_REF_M = 20.0
EXPOSURE_COST = 8.0  # extra search cost per unit exposure (search steering only; the reported score is separate)
TIGHT_COST = 1.0
DEFAULT_WEIGHTS = {"exposure": 0.5, "clearance": 0.2, "length": 0.15, "retreat": 0.15}
LOW_CONFIDENCE_EXPOSURE_FACTOR = 1.25  # conservative: unsure inputs raise exposure
TIME_BUDGET_S = 20.0
MAX_ROUTES = 10


def _bad(msg: str, code: str = E.BAD_PARAMETER) -> E.InputValidationError:
    return E.InputValidationError(msg, code=code)


@dataclass
class Grid:
    origin: np.ndarray  # lower corner of the grid (cell 0,0,0)
    vox: float
    occ: np.ndarray  # (nx,ny,nz) bool, True = block or ground
    entry: np.ndarray  # (nx,ny,nz) bool, free boundary cell whose outward neighbour is free (open to the outside)
    ground_z: float

    @property
    def shape(self):
        return self.occ.shape

    def centre(self, idx) -> np.ndarray:
        return self.origin + (np.asarray(idx, dtype=float) + 0.5) * self.vox

    def index_of(self, p) -> tuple[int, int, int] | None:
        i = np.floor((np.asarray(p, dtype=float) - self.origin) / self.vox).astype(int)
        if np.any(i < 0) or np.any(i >= np.array(self.shape)):
            return None
        return int(i[0]), int(i[1]), int(i[2])


def _tick(deadline: float | None) -> None:
    if deadline is not None and time.monotonic() > deadline:
        raise _bad("route search time budget exceeded", E.ANALYSIS_TIMEOUT)


def _near_box(e, pts: np.ndarray, pad: float) -> np.ndarray:
    """Indices of the points inside the element's bounding box grown by pad (the only ones that can matter)."""
    lo, hi = e.vertices.min(axis=0) - pad, e.vertices.max(axis=0) + pad
    return np.nonzero(np.all((pts >= lo) & (pts <= hi), axis=1))[0]


def _occupied(scene: Scene, pts: np.ndarray, deadline: float | None = None) -> np.ndarray:
    occ = pts[:, 2] < scene.ground_z
    for e in scene.elements:
        _tick(deadline)
        idx = _near_box(e, pts, 1e-9)
        if len(idx):
            occ[idx] |= (pts[idx] @ e.eq[:, :3].T + e.eq[:, 3]).max(axis=1) <= 0
    return occ


def build_grid(scene: Scene, vox: float = DEFAULT_VOXEL_M, deadline: float | None = None) -> Grid:
    if isinstance(vox, bool) or not isinstance(vox, (int, float)) or not (MIN_VOXEL_M <= vox <= MAX_VOXEL_M):
        raise _bad(f"voxel size must be between {MIN_VOXEL_M} and {MAX_VOXEL_M} m")
    if scene.cavity:
        lo, hi = (np.array(c, dtype=float) for c in scene.cavity)
    else:
        allv = np.vstack([e.vertices for e in scene.elements])
        lo, hi = allv.min(axis=0), allv.max(axis=0)
    lo[2] = max(lo[2], scene.ground_z)
    n = np.ceil((hi - lo) / vox - 1e-9).astype(int)
    if np.any(n < 1) or int(np.prod(n + 2)) > MAX_VOXELS:
        raise _bad(f"the cavity grid would have more than {MAX_VOXELS} cells: use a larger voxel", E.GRID_TOO_LARGE)
    pad = n + 2  # one extra cell all round so the outside neighbour of a boundary cell can be tested
    origin = lo - vox
    ii = np.indices(tuple(pad)).reshape(3, -1).T
    pts = origin + (ii + 0.5) * vox
    occ_p = _occupied(scene, pts, deadline).reshape(tuple(pad))
    # cells strictly inside the cavity box only: outside the cavity box counts as not part of the void map
    inner = np.zeros(tuple(pad), dtype=bool)
    inner[1:-1, 1:-1, 1:-1] = True
    occ = occ_p[1:-1, 1:-1, 1:-1].copy()
    entry = np.zeros(tuple(n), dtype=bool)
    free_out = ~occ_p
    for ax in (0, 1):  # lateral faces only: rescuers do not enter through the roof or the floor
        for side in (0, -1):
            sl = [slice(1, -1)] * 3
            sl_out = list(sl)
            sl_in = list(sl)
            sl_in[ax] = 1 if side == 0 else pad[ax] - 2
            sl_out[ax] = 0 if side == 0 else pad[ax] - 1
            sl_in_idx = tuple(sl_in)
            sl_out_idx = tuple(sl_out)
            m = ~occ_p[sl_in_idx] & free_out[sl_out_idx]
            tgt = [slice(None)] * 3
            tgt[ax] = 0 if side == 0 else n[ax] - 1
            entry[tuple(tgt)] |= m
    return Grid(lo.copy(), float(vox), occ, entry, scene.ground_z)


def _run_length(free: np.ndarray, axis: int) -> np.ndarray:
    """Number of consecutive free cells (including this one) along ``axis`` that contain each cell; 0 if occupied."""
    f = np.moveaxis(free, axis, 0)
    n = f.shape[0]
    fwd = np.zeros(f.shape, dtype=np.int32)
    bwd = np.zeros(f.shape, dtype=np.int32)
    for i in range(n):
        fwd[i] = np.where(f[i], (fwd[i - 1] if i else 0) + 1, 0)
    for i in range(n - 1, -1, -1):
        bwd[i] = np.where(f[i], (bwd[i + 1] if i < n - 1 else 0) + 1, 0)
    out = np.where(f, fwd + bwd - 1, 0)
    return np.moveaxis(out, 0, axis)


def _up_run(free: np.ndarray) -> np.ndarray:
    """Free cells from this one upward (the headroom of a crawler standing here)."""
    n = free.shape[2]
    out = np.zeros(free.shape, dtype=np.int32)
    for k in range(n - 1, -1, -1):
        out[:, :, k] = np.where(free[:, :, k], (out[:, :, k + 1] if k < n - 1 else 0) + 1, 0)
    return out


@dataclass
class Field:
    """Derived per-cell data for one grid."""

    free: np.ndarray
    floor: np.ndarray  # solid directly below (block or ground, or the bottom of the grid when it sits on the ground)
    rx: np.ndarray  # free extent along x through the cell (metres)
    ry: np.ndarray
    head: np.ndarray  # headroom (metres)


def derive(grid: Grid) -> Field:
    free = ~grid.occ
    below = np.zeros_like(free)
    below[:, :, 1:] = grid.occ[:, :, :-1]
    below[:, :, 0] = grid.origin[2] <= grid.ground_z + 1e-9  # bottom layer rests on the ground
    return Field(
        free,
        below,
        _run_length(free, 0) * grid.vox,
        _run_length(free, 1) * grid.vox,
        _up_run(free) * grid.vox,
    )


def walkable(f: Field, width: float, height: float) -> np.ndarray:
    return f.free & f.floor & (f.head >= height - 1e-9) & ((f.rx >= width - 1e-9) | (f.ry >= width - 1e-9))


_MOVES = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) if (dx, dy, dz) != (0, 0, 0)]


def _cross_width(f: Field, c, move) -> float:
    """Free width across the direction of travel at cell c (diagonals and vertical moves use the narrower axis)."""
    dx, dy, _ = move
    if dx and not dy:
        return float(f.ry[c])
    if dy and not dx:
        return float(f.rx[c])
    return float(min(f.rx[c], f.ry[c]))


def astar(
    grid: Grid,
    f: Field,
    ok: np.ndarray,
    sources: list[tuple[int, int, int]],
    goal_mask: np.ndarray,
    width: float,
    extra_cost: np.ndarray | None = None,
    deadline: float | None = None,
) -> list[tuple[int, int, int]] | None:
    """Cheapest path from any source cell to any cell in goal_mask over walkable cells (26-connectivity).

    Step cost = length * (1 + extra_cost[target]); heuristic = straight-line distance to the nearest lateral face of the
    grid (every goal cell is on one), which never exceeds the true cost. Returns the cell list from source to goal."""
    shape = grid.shape
    v = grid.vox
    ext = extra_cost if extra_cost is not None else np.zeros(shape)
    lat = np.array(shape[:2]) * v

    def h(c):
        x, y = (c[0] + 0.5) * v, (c[1] + 0.5) * v
        return max(0.0, min(x, y, lat[0] - x, lat[1] - y) - 0.5 * v)

    g = {}
    parent = {}
    heap = []
    for s in sources:
        g[s] = 0.0
        heapq.heappush(heap, (h(s), 0.0, s))
    done = set()
    n_pop = 0
    while heap:
        _, gc, c = heapq.heappop(heap)
        if c in done:
            continue
        done.add(c)
        n_pop += 1
        if deadline is not None and n_pop % 2048 == 0 and time.monotonic() > deadline:
            raise _bad("route search time budget exceeded", E.ANALYSIS_TIMEOUT)
        if goal_mask[c]:
            path = [c]
            while c in parent:
                c = parent[c]
                path.append(c)
            return path[::-1]
        for m in _MOVES:
            t = (c[0] + m[0], c[1] + m[1], c[2] + m[2])
            if not (0 <= t[0] < shape[0] and 0 <= t[1] < shape[1] and 0 <= t[2] < shape[2]) or t in done:
                continue
            if not ok[t]:
                continue
            if _cross_width(f, t, m) < width - 1e-9:
                continue
            ng = gc + v * math.sqrt(m[0] ** 2 + m[1] ** 2 + m[2] ** 2) * (1.0 + float(ext[t]))
            if ng < g.get(t, math.inf) - 1e-12:
                g[t] = ng
                parent[t] = c
                heapq.heappush(heap, (ng + h(t), ng, t))
    return None


def exposure_field(
    scene: Scene,
    grid: Grid,
    element_risk: dict[str, float],
    margin: float,
    factor: float,
    deadline: float | None = None,
) -> np.ndarray:
    """Per-cell exposure in 0..1: for each element, p_keystone * max(0, 1 - distance/margin); the largest wins."""
    shape = grid.shape
    ii = np.indices(shape).reshape(3, -1).T
    pts = grid.origin + (ii + 0.5) * grid.vox
    out = np.zeros(len(pts))
    for e in scene.elements:
        p = element_risk.get(e.id, 0.0)
        if p <= 0:
            continue
        _tick(deadline)
        idx = _near_box(e, pts, margin)  # beyond the margin the exposure is 0
        if not len(idx):
            continue
        d = np.maximum((pts[idx] @ e.eq[:, :3].T + e.eq[:, 3]).max(axis=1), 0.0)  # lower bound of the distance outside
        out[idx] = np.maximum(out[idx], p * np.clip(1.0 - d / margin, 0.0, 1.0))
    return np.clip(out * factor, 0.0, 1.0).reshape(shape)


def _path_stats(grid, f, path, expo, width, height, retreat_width):
    v = grid.vox
    steps = [(path[i], path[i + 1]) for i in range(len(path) - 1)]
    lengths = [v * math.sqrt(sum((b[k] - a[k]) ** 2 for k in range(3))) for a, b in steps]
    e_len = sum(float(expo[b]) * ln for (_, b), ln in zip(steps, lengths, strict=True))
    crosses = [_cross_width(f, b, (b[0] - a[0], b[1] - a[1], b[2] - a[2])) for a, b in steps] or [
        min(float(f.rx[path[0]]), float(f.ry[path[0]]))
    ]
    heads = [float(f.head[c]) for c in path]
    worst_e = max(path, key=lambda c: float(expo[c]))
    narrow_i = int(np.argmin(crosses))
    narrow_cell = steps[narrow_i][1] if steps else path[0]
    # retreat: backing out (reverse order) must also clear the wider extraction width and be walkable at every cell
    retreat_ok = min(crosses) >= retreat_width - 1e-9 and all(h >= height - 1e-9 for h in heads)
    return {
        "length_m": sum(lengths),
        "exposure_m": e_len,
        "max_exposure": float(expo[worst_e]),
        "worst_exposure_cell": worst_e,
        "min_width_m": float(min(crosses)),
        "narrow_cell": narrow_cell,
        "min_height_m": float(min(heads)),
        "retreat_ok": bool(retreat_ok),
    }


def _score(st, weights, width):
    terms = {
        "exposure": min(1.0, st["exposure_m"] / EXPOSURE_REF_M),
        "clearance": float(np.clip((1.5 * width - st["min_width_m"]) / (0.5 * width), 0.0, 1.0)),
        "length": min(1.0, st["length_m"] / LENGTH_REF_M),
        "retreat": 0.0 if st["retreat_ok"] else 1.0,
    }
    return sum(weights[k] * terms[k] for k in terms), terms


def _normalise_weights(weights: dict | None) -> dict:
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        if set(weights) - set(DEFAULT_WEIGHTS):
            raise _bad(f"unknown weight(s): {sorted(set(weights) - set(DEFAULT_WEIGHTS))}")
        for k, x in weights.items():
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not (0 <= x <= 1e6):
                raise _bad(f"weight '{k}' must be a number from 0 to 1e6")
            w[k] = float(x)
    tot = sum(w.values())
    if tot <= 0:
        raise _bad("weights must not all be zero")
    return {k: x / tot for k, x in w.items()}


def _reason(i, r, st, terms, nearest_red):
    parts = [f"{st['length_m']:.1f} m"]
    if st["max_exposure"] > 0:
        parts.append(f"passes within {EXPOSURE_MARGIN_M:g} m of a likely keystone ({nearest_red}) at its worst point")
    else:
        parts.append(
            f"keeps at least {EXPOSURE_MARGIN_M:g} m (assumed margin) from elements flagged as possible keystones"
        )
    parts.append(f"narrowest {st['min_width_m']:.2f} m")
    parts.append(
        "a rescuer can back out" if st["retreat_ok"] else "backing out with a casualty is NOT possible (narrow point)"
    )
    return "; ".join(parts) + "."


def find_routes(
    scene: Scene,
    element_risk: dict[str, float] | None = None,
    low_confidence: bool = False,
    victim: tuple[float, float, float] | None = None,
    zone_radius_m: float = 0.5,
    k: int = 5,
    vox: float = DEFAULT_VOXEL_M,
    width: float = DEFAULT_WIDTH_M,
    height: float = DEFAULT_HEIGHT_M,
    retreat_width: float = DEFAULT_RETREAT_WIDTH_M,
    weights: dict | None = None,
) -> dict:
    t0 = time.monotonic()
    deadline = t0 + TIME_BUDGET_S
    for name, val, lo, hi in (
        ("clearance width", width, 0.2, 2.0),
        ("clearance height", height, 0.2, 2.0),
        ("retreat width", retreat_width, 0.2, 3.0),
        ("zone radius", zone_radius_m, 0.1, 5.0),
    ):
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not (lo <= val <= hi):
            raise _bad(f"{name} must be between {lo} and {hi} m")
    if isinstance(k, bool) or not isinstance(k, int) or not (1 <= k <= MAX_ROUTES):
        raise _bad(f"k must be an integer between 1 and {MAX_ROUTES}")
    w = _normalise_weights(weights)
    vic = victim or scene.victim_m
    if vic is None or len(vic) != 3 or not all(isinstance(c, (int, float)) and math.isfinite(c) for c in vic):
        raise _bad("no victim position: give one or set it in the scene")
    vic = np.array(vic, dtype=float)
    grid = build_grid(scene, vox, deadline)
    f = derive(grid)
    ok = walkable(f, width, height)
    base = {
        "settings": {
            "voxel_m": vox,
            "width_m": width,
            "height_m": height,
            "retreat_width_m": retreat_width,
            "zone_radius_m": zone_radius_m,
            "k": k,
            "weights": w,
            "exposure_margin_m": EXPOSURE_MARGIN_M,
            "grid_cells": int(np.prod(grid.shape)),
            "walkable_cells": int(ok.sum()),
            "assumptions": "clearance limits, exposure margin and score weights are developer assumptions",
        },
        "victim_m": [float(c) for c in vic],
        "notice": NOTICE,
    }
    # goal zone: walkable cells within the radius of the victim
    ii = np.indices(grid.shape).reshape(3, -1).T
    cen = grid.origin + (ii + 0.5) * grid.vox
    near = (np.linalg.norm(cen - vic, axis=1) <= zone_radius_m).reshape(grid.shape)
    goal = near & ok & _line_of_sight(grid, vic)
    inside = grid.index_of(vic) is not None
    if not inside:
        return {
            **base,
            "routes": [],
            "verdict": "no_route",
            "message": "The victim position is outside the mapped cavity.",
            "elapsed_s": 0.0,
        }
    vi = grid.index_of(vic)
    if vi is not None and grid.occ[vi]:
        return {
            **base,
            "routes": [],
            "verdict": "no_route",
            "message": "The victim position is inside a block: blocks would have to be removed first. "
            "This tool routes through existing void only.",
            "elapsed_s": round(time.monotonic() - t0, 3),
        }
    if not goal.any():
        return {
            **base,
            "routes": [],
            "verdict": "no_route",
            "message": "No walkable cell in the victim zone (blocked region, or zone too small).",
            "elapsed_s": round(time.monotonic() - t0, 3),
        }
    sources = [tuple(int(x) for x in c) for c in np.argwhere(goal)]
    entry = grid.entry & ok
    if not entry.any():
        return {
            **base,
            "routes": [],
            "verdict": "no_route",
            "message": "The cavity has no open, walkable entry for the clearance limits used.",
            "elapsed_s": round(time.monotonic() - t0, 3),
        }
    risk = element_risk or {}
    expo = exposure_field(
        scene, grid, risk, EXPOSURE_MARGIN_M, LOW_CONFIDENCE_EXPOSURE_FACTOR if low_confidence else 1.0, deadline
    )
    pen = np.zeros(grid.shape)
    found: list[list] = []
    sets: list[set] = []
    for _attempt in range(3 * k):
        if len(found) >= k:
            break
        cost = EXPOSURE_COST * expo + pen
        path = astar(grid, f, ok, sources, entry, width, cost, deadline)
        if path is None:
            break
        path = path[::-1]  # entry -> victim zone
        cs = set(path)
        if any(len(cs & s) / len(cs | s) >= 0.7 for s in sets):
            pen += 3.0 * _dilate(path, grid.shape, int(round(0.3 / grid.vox)))
            if pen.max() > 60:
                break
            continue
        found.append(path)
        sets.append(cs)
        pen += 3.0 * _dilate(path, grid.shape, int(round(0.3 / grid.vox)))
    routes = []
    for path in found:
        st = _path_stats(grid, f, path, expo, width, height, retreat_width)
        score, terms = _score(st, w, width)
        wc = grid.centre(st["worst_exposure_cell"])
        nearest = _nearest_risky(scene, risk, wc)
        routes.append(
            {
                "score": round(score, 4),
                "terms": {a: round(b, 4) for a, b in terms.items()},
                "length_m": round(st["length_m"], 3),
                "exposure_m": round(st["exposure_m"], 4),
                "max_exposure": round(st["max_exposure"], 4),
                "min_width_m": round(st["min_width_m"], 3),
                "min_height_m": round(st["min_height_m"], 3),
                "retreat_ok": st["retreat_ok"],
                "worst_point": {
                    "exposure_m": [round(float(c), 3) for c in wc],
                    "narrowest_m": [round(float(c), 3) for c in grid.centre(st["narrow_cell"])],
                    "nearest_element": nearest,
                },
                "points": [[round(float(c), 3) for c in grid.centre(c)] for c in _thin(path)],
                "_path": path,
                "_st": st,
            }
        )
    routes.sort(key=lambda r: (r["score"], r["length_m"]))
    for i, r in enumerate(routes):
        r["rank"] = i + 1
        r["reason"] = _reason(i, r, r.pop("_st"), r["terms"], r["worst_point"]["nearest_element"] or "none")
        r.pop("_path")
    verdict = "no_route"
    msg = "No route from an open entry to the victim zone exists at these clearance limits."
    if routes:
        best = routes[0]
        if best["retreat_ok"] and best["max_exposure"] == 0:
            verdict, msg = (
                "lower_risk_route",
                "The top route keeps clear of likely keystones and allows backing out. This is a screening estimate.",
            )
        else:
            verdict = "no_lower_risk_route"
            msg = (
                "No lower-risk route found: the best available route "
                + (
                    "passes within the exposure margin of a possible keystone"
                    if best["max_exposure"] > 0
                    else "cannot be backed out with a casualty"
                )
                + ". Decide with a qualified engineer."
            )
    return {**base, "routes": routes, "verdict": verdict, "message": msg, "elapsed_s": round(time.monotonic() - t0, 3)}


def _line_of_sight(grid: Grid, vic: np.ndarray) -> np.ndarray:
    """Cells whose straight line to the victim crosses no occupied cell (a thin wall between them blocks it)."""
    out = np.zeros(grid.shape, dtype=bool)
    idx = grid.index_of(vic)
    if idx is None or grid.occ[idx]:
        return out  # the victim position itself is inside a block
    ii = np.indices(grid.shape).reshape(3, -1).T
    cen = grid.origin + (ii + 0.5) * grid.vox
    near = ~grid.occ.reshape(-1) & (np.linalg.norm(cen - vic, axis=1) <= 5.0 + grid.vox)
    top = np.array(grid.shape) - 1
    for j in np.nonzero(near)[0]:
        p = cen[j]
        n = max(2, int(np.ceil(np.linalg.norm(p - vic) / (0.5 * grid.vox))))
        pts = vic + (p - vic) * (np.arange(n + 1) / n)[:, None]
        k = np.clip(np.floor((pts - grid.origin) / grid.vox).astype(int), 0, top)
        out[tuple(ii[j])] = not grid.occ[k[:, 0], k[:, 1], k[:, 2]].any()
    return out


def _dilate(path, shape, r: int) -> np.ndarray:
    m = np.zeros(shape)
    for c in path:
        sl = tuple(slice(max(0, c[a] - r), min(shape[a], c[a] + r + 1)) for a in range(3))
        m[sl] = 1.0
    return m


def _thin(path, every: int = 3):
    if len(path) <= 2:
        return path
    return path[::every] + ([path[-1]] if (len(path) - 1) % every else [])


def _nearest_risky(scene: Scene, risk: dict, p) -> str | None:
    best, who = math.inf, None
    for e in scene.elements:
        if risk.get(e.id, 0.0) <= 0:
            continue
        d = max(float((e.eq[:, :3] @ p + e.eq[:, 3]).max()), 0.0)
        if d < best:
            best, who = d, e.id
    return who
