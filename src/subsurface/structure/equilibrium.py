"""Rigid-block limit-equilibrium solver (ITERATION_008).

Static analysis of rigid convex blocks with dry Coulomb friction and no tension (no mortar, no cohesion: conservative
for a rubble pile, pessimistic for mortared masonry). It is NOT a dynamic simulation and does not predict how a
collapse unfolds; it answers "can these blocks, in this position, be held in static equilibrium by contact forces?".

Method: every contact patch gets force generators f = beta * (n + mu * d_k), beta >= 0, with d_k eight tangent
directions spaced 45 degrees apart (a linearised friction cone: exact along the tangent axes, at worst cos(22.5 deg)
= 0.924 of mu in between). Unknown beta are found by a linear programme (SciPy / HiGHS) that balances force and moment
of every standing block under gravity plus an optional horizontal load factor.

Two questions are asked of the LP:
  * ``standing_set``: which blocks can stay (the largest set that is statically admissible; supports given by fallen
    blocks do not count). Union of admissible sets is admissible, so the largest set is unique.
  * ``margin``: the largest horizontal load factor lambda (fraction of own weight, +-x / +-y) the standing set still
    resists. 0 means no reserve.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.optimize import linprog
from scipy.spatial import ConvexHull, HalfspaceIntersection, QhullError

from .. import errors as E
from .scene import CONTACT_TOL_M, Scene, _bad

G = 9.81
N_GEN = 8
MAX_BLOCKS_ANALYSED = 60
MAX_LP_COLUMNS = 20000  # contact points x 8 generators; above this the scene is refused (time and memory cap)
MAX_POINTS_PER_CONTACT = 12
LAMBDA_CAP = 5.0
_ANG = np.arange(N_GEN) * (2 * np.pi / N_GEN)


@dataclass
class Contact:
    i: int  # block index; the normal points from i to j
    j: int  # block index or -1 for the ground (then i is the block and the normal points from ground to block: +z)
    n: np.ndarray
    points: np.ndarray  # (m, 3)


def _tangents(n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """t1 = the down-slope direction in the contact plane (so an inclined plane slides exactly along a generator)."""
    down = np.array([0.0, 0.0, -1.0])
    t = down - np.dot(down, n) * n
    if np.linalg.norm(t) < 1e-6:  # horizontal plane: any direction; use +x so that +-x and +-y are generators
        t = np.array([1.0, 0.0, 0.0])
    t = t / np.linalg.norm(t)
    return t, np.cross(n, t)


def _patch(a, b, tol: float):
    eq = np.vstack([a.eq, b.eq]).copy()
    eq[:, 3] -= tol
    a_ub = np.hstack([eq[:, :3], np.ones((len(eq), 1))])
    res = linprog(c=[0, 0, 0, -1], A_ub=a_ub, b_ub=-eq[:, 3], bounds=[(None, None)] * 3 + [(0, None)], method="highs")
    if res.status != 0 or res.x is None or res.x[3] <= 1e-9:
        return None
    try:
        return HalfspaceIntersection(eq, res.x[:3]).intersections
    except QhullError:
        return None


def _hull_corners_2d(pts: np.ndarray, n: np.ndarray) -> np.ndarray:
    pts = np.unique(np.round(pts, 6), axis=0)
    if len(pts) <= 2:
        return pts
    t1, t2 = _tangents(n)
    uv = np.c_[pts @ t1, pts @ t2]
    try:
        h = ConvexHull(uv)
        return pts[h.vertices][:MAX_POINTS_PER_CONTACT]
    except QhullError:  # collinear: keep the two extremes
        k = np.argsort(uv[:, 0] + 1e-3 * uv[:, 1])
        return pts[[k[0], k[-1]]]


def build_contacts(
    scene: Scene, tol: float = CONTACT_TOL_M, deadline: float | None = None
) -> tuple[list[Contact], list[str]]:
    """Contact patches between blocks and with the ground. Contacts whose geometry is not a face/edge/vertex resting on
    a plane (e.g. edge-on-edge) are skipped and reported: a missing contact only removes support (conservative)."""
    els = scene.elements
    if len(els) > MAX_BLOCKS_ANALYSED:
        raise _bad(f"analysis is limited to {MAX_BLOCKS_ANALYSED} elements", E.SCENE_TOO_LARGE)
    out: list[Contact] = []
    skipped: list[str] = []
    for i, e in enumerate(els):
        v = e.vertices
        low = v[v[:, 2] <= scene.ground_z + tol]
        if len(low):
            p = low.copy()
            p[:, 2] = scene.ground_z
            out.append(Contact(i, -1, np.array([0.0, 0.0, 1.0]), _hull_corners_2d(p, np.array([0.0, 0.0, 1.0]))))
    for i, j in scene.near_pairs(tol):
        if deadline is not None and time.monotonic() > deadline:
            raise _bad("analysis time budget exceeded", E.ANALYSIS_TIMEOUT)
        a, b = els[i], els[j]
        patch = _patch(a, b, tol)
        if patch is None:
            continue
        p0 = patch.mean(axis=0)
        cands = [a.eq[k, :3] for k in range(len(a.eq))] + [-b.eq[k, :3] for k in range(len(b.eq))]
        chosen, best = None, np.inf
        for n in cands:
            spread = float(np.max(np.abs((patch - p0) @ n)))
            if (
                spread <= 2 * tol + 1e-9
                and np.all((a.vertices - p0) @ n <= tol + 1e-9)
                and np.all((b.vertices - p0) @ n >= -tol - 1e-9)
                and spread < best - 1e-12  # the flattest accepted plane: a sliver at a corner must not pick a side face
            ):
                chosen, best = n / np.linalg.norm(n), spread
        if chosen is None:
            skipped.append(f"{a.id}-{b.id}")
            continue
        proj = patch - np.outer((patch - p0) @ chosen, chosen)
        out.append(Contact(i, j, chosen, _hull_corners_2d(proj, chosen)))
    return out, skipped


class EquilibriumModel:
    """Contacts and mass data of a scene, reused for many solves (different mu, standing sets, removals)."""

    def __init__(self, scene: Scene, deadline: float | None = None):
        self.scene = scene
        self.nb = len(scene.elements)
        self.deadline = deadline
        self.contacts, self.skipped = build_contacts(scene, deadline=deadline)
        self.w = np.array([e.mass_kg * G for e in scene.elements])
        self.wn = self.w / self.w.sum()  # weights normalised to total 1
        self.c = np.array([e.centroid for e in scene.elements])
        lo = np.min([e.vertices.min(axis=0) for e in scene.elements], axis=0)
        hi = np.max([e.vertices.max(axis=0) for e in scene.elements], axis=0)
        self.L = float(max(np.linalg.norm(hi - lo), 1e-3))
        self._build_columns()

    # ---- LP columns: col = Cn + mu * Cd (rows 6 per block: fx fy fz, mx my mz / L) --------------------------------
    def _build_columns(self) -> None:
        if sum(len(c.points) for c in self.contacts) * N_GEN > MAX_LP_COLUMNS:
            raise _bad(f"too many contact points to analyse (limit {MAX_LP_COLUMNS // N_GEN})", E.SCENE_TOO_LARGE)
        rows, cols, vn, vd = [], [], [], []
        owner_i, owner_j = [], []
        k = 0
        for c in self.contacts:
            t1, t2 = _tangents(c.n)
            dirs = np.cos(_ANG)[:, None] * t1 + np.sin(_ANG)[:, None] * t2
            for p in c.points:
                for d in dirs:
                    for body, sign in ((c.j, 1.0), (c.i, -1.0)) if c.j >= 0 else ((c.i, 1.0),):
                        rn, rd = sign * c.n, sign * d
                        mom_n = np.cross(p - self.c[body], rn) / self.L
                        mom_d = np.cross(p - self.c[body], rd) / self.L
                        for r in range(3):
                            rows += [6 * body + r, 6 * body + 3 + r]
                            cols += [k, k]
                            vn += [rn[r], mom_n[r]]
                            vd += [rd[r], mom_d[r]]
                    owner_i.append(c.i)
                    owner_j.append(c.j)
                    k += 1
        self.ncol = k
        shape = (6 * self.nb, k)
        self.Cn = sparse.csc_matrix((vn, (rows, cols)), shape=shape)
        self.Cd = sparse.csc_matrix((vd, (rows, cols)), shape=shape)
        self.col_i = np.array(owner_i, dtype=int)
        self.col_j = np.array(owner_j, dtype=int)

    def _active(self, standing: np.ndarray) -> np.ndarray:
        """Columns usable when only ``standing`` blocks exist: both bodies standing (ground always is)."""
        ok_i = standing[self.col_i]
        ok_j = np.where(self.col_j >= 0, standing[np.maximum(self.col_j, 0)], True)
        return ok_i & ok_j

    def _system(self, standing: np.ndarray, mu: float):
        act = np.flatnonzero(self._active(standing))
        a = (self.Cn[:, act] + mu * self.Cd[:, act]).tocsr()
        rows = (
            np.concatenate([np.arange(6 * b, 6 * b + 6) for b in np.flatnonzero(standing)])
            if standing.any()
            else np.array([], int)
        )
        return a[rows, :], rows, act

    def _check_time(self) -> None:
        if self.deadline is not None and time.monotonic() > self.deadline:
            raise _bad("analysis time budget exceeded", E.ANALYSIS_TIMEOUT)

    def _lp(self, *args, **kw):
        """linprog with the remaining time budget passed to HiGHS (interrupts a long solve, not only between solves)."""
        opts = {}
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise _bad("analysis time budget exceeded", E.ANALYSIS_TIMEOUT)
            opts["time_limit"] = float(remaining)
        r = linprog(*args, method="highs", options=opts, **kw)
        if r.status == 1:
            raise _bad("analysis time budget exceeded", E.ANALYSIS_TIMEOUT)
        return r

    # ---- residual (is this standing set admissible?) ---------------------------------------------------------------
    def residuals(self, standing: np.ndarray, mu: float) -> np.ndarray:
        """Per-block unbalanced force/moment (normalised units) of the best-effort balance; ~0 when admissible."""
        self._check_time()
        res = np.zeros(self.nb)
        if not standing.any():
            return res
        a, rows, _ = self._system(standing, mu)
        rhs = np.zeros(6 * self.nb)
        rhs[2::6] = self.wn
        rhs = rhs[rows]
        m, n = a.shape
        eye = sparse.identity(m, format="csr")
        a_eq = sparse.hstack([a, eye, -eye], format="csr")
        cost = np.concatenate([np.zeros(n), np.ones(2 * m)])
        r = self._lp(cost, A_eq=a_eq, b_eq=rhs, bounds=(0, None))
        if r.status != 0:
            raise _bad("equilibrium solve failed", E.SCENE_TOO_LARGE)
        slack = r.x[n : n + m] + r.x[n + m :]
        blocks = rows // 6
        np.add.at(res, blocks, slack)
        return res

    def admissible(self, standing: np.ndarray, mu: float) -> tuple[bool, np.ndarray]:
        res = self.residuals(standing, mu)
        thr = 1e-5 * self.wn + 1e-9
        bad = standing & (res > thr)
        return not bad.any(), res

    # ---- largest standing set ---------------------------------------------------------------------------------------
    def standing_set(
        self, mu: float, removed: frozenset[int] = frozenset(), start: np.ndarray | None = None
    ) -> np.ndarray:
        s = np.ones(self.nb, dtype=bool) if start is None else start.copy()
        for r in removed:
            s[r] = False
        dropped: list[int] = []
        while True:
            ok, res = self.admissible(s, mu)
            if ok:
                break
            thr = 1e-5 * self.wn + 1e-9
            bad = np.flatnonzero(s & (res > thr))
            if not len(bad):
                bad = np.array([int(np.argmax(np.where(s, res, -1)))])
            s[bad] = False
            dropped += [int(b) for b in bad]
        # repair: the residual rule may drop blocks that are actually fine (it blames where the slack is cheapest).
        # Re-add dropped blocks, singly and as connected groups, while the set stays admissible.
        pool = [d for d in dropped if d not in removed]
        changed = True
        while changed and pool:
            changed = False
            for grp in self._groups(pool):
                if not self._attached(s, grp):
                    continue  # touches neither the ground nor a standing block: cannot stand, skip the LP
                t = s.copy()
                t[grp] = True
                if self.admissible(t, mu)[0]:
                    s = t
                    pool = [p for p in pool if p not in grp]
                    changed = True
                    break
        return s

    def _attached(self, s: np.ndarray, grp: list[int]) -> bool:
        g = set(grp)
        for c in self.contacts:
            if c.j < 0:
                if c.i in g:
                    return True
            elif (c.i in g and s[c.j]) or (c.j in g and s[c.i]):
                return True
        return False

    def _groups(self, pool: list[int]):
        singles = [[p] for p in pool]
        adj: dict[int, set[int]] = {p: set() for p in pool}
        for c in self.contacts:
            if c.j >= 0 and c.i in adj and c.j in adj:
                adj[c.i].add(c.j)
                adj[c.j].add(c.i)
        seen, comps = set(), []
        for p in pool:
            if p in seen:
                continue
            comp, stack = [], [p]
            while stack:
                q = stack.pop()
                if q in seen:
                    continue
                seen.add(q)
                comp.append(q)
                stack += list(adj[q] - seen)
            comps.append(comp)
        big = sorted((c for c in comps if len(c) > 1), key=len, reverse=True)
        everything = [list(itertools.chain.from_iterable(comps))] if len(comps) > 1 else []
        return everything + big + singles

    # ---- margin ---------------------------------------------------------------------------------------------------
    def margin(self, standing: np.ndarray, mu: float) -> float:
        """Largest horizontal load factor (fraction of own weight) resisted in +-x and +-y (minimum of the four)."""
        self._check_time()
        if not standing.any():
            return 0.0
        a, rows, _ = self._system(standing, mu)
        base = np.zeros(6 * self.nb)
        base[2::6] = self.wn
        best = LAMBDA_CAP
        for h in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = np.zeros(6 * self.nb)
            q[0::6], q[1::6] = self.wn * h[0], self.wn * h[1]
            n = a.shape[1]
            a_eq = sparse.hstack([a, sparse.csr_matrix(q[rows].reshape(-1, 1))], format="csr")
            cost = np.zeros(n + 1)
            cost[-1] = -1.0
            r = self._lp(cost, A_eq=a_eq, b_eq=base[rows], bounds=[(0, None)] * n + [(0, LAMBDA_CAP)])
            if r.status == 2:  # infeasible even without load: no reserve
                lam = 0.0
            elif r.status == 0:
                lam = float(r.x[-1])
            else:  # numerical trouble: never read as "no loss"
                raise _bad("margin solve failed", E.SCENE_TOO_LARGE)
            best = min(best, lam)
        return max(best, 0.0)
