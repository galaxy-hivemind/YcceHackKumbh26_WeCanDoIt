"""3-D TDOA solve with a velocity prior (FR-LOC-008/009/012).

Model (straight rays, homogeneous velocity v):  tau_ij = (|r - s_i| - |r - s_j|) / v.
Unknowns r = (x, y, z) and v. v has a Gaussian prior; it is marginalised on a grid for the probability
cloud and fitted (with the prior as an extra residual) in the final least-squares refinement so the
returned covariance includes velocity uncertainty.

Constraint: sources are below the surface, z in [-z_max_depth, -z_min_depth]. For a coplanar sensor
array this constraint is what removes the mirror ambiguity.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares
from scipy.special import logsumexp

from .. import errors as E


@dataclass
class TdoaConfig:
    v_prior: tuple[float, float] = (3000.0, 300.0)  # mean, std (m/s)  -- an ASSUMPTION, not a material fact
    grid_step_xy_m: float = 1.0
    grid_step_z_m: float = 0.5
    margin_m: float = 10.0
    z_min_depth_m: float = 0.5
    z_max_depth_m: float = 15.0
    n_v: int = 9
    cloud_mass: float = 0.99
    cloud_max_points: int = 3000
    cov_inflation: float = 0.17  # calibrated on synthetic dev seeds; see ENGINEERING_VALIDATION.md


@dataclass
class TdoaSolution:
    position: np.ndarray
    velocity: float
    covariance: np.ndarray  # 3x3 (m^2), velocity uncertainty marginalised
    chi2: float
    dof: int
    converged: bool
    cond: float
    cloud: dict = field(default_factory=dict)
    grid_peak: np.ndarray | None = None


def _pairs_arrays(pairs: list[tuple[int, int]]) -> tuple[np.ndarray, np.ndarray]:
    a = np.array(pairs, dtype=int)
    return a[:, 0], a[:, 1]


MAX_VOXELS = 2_000_000
MAX_VOXEL_PAIRS = 8_000_000  # voxels x pairs; solve_tdoa holds ~5 such float64 matrices at once (~320 MB)


def check_grid_budget(pos: np.ndarray, n_pairs: int, cfg: TdoaConfig) -> None:
    span = pos[:, :2].max(axis=0) - pos[:, :2].min(axis=0) + 2 * cfg.margin_m
    nz = int((cfg.z_max_depth_m - cfg.z_min_depth_m) / cfg.grid_step_z_m) + 1
    voxels = (span[0] / cfg.grid_step_xy_m + 1) * (span[1] / cfg.grid_step_xy_m + 1) * nz
    if voxels > MAX_VOXELS or voxels * n_pairs > MAX_VOXEL_PAIRS:
        raise E.InputValidationError(
            "sensor array too large for the search grid (reduce extent or number of channels)", code=E.GRID_TOO_LARGE
        )


def _grid(pos: np.ndarray, cfg: TdoaConfig):
    lo = pos[:, :2].min(axis=0) - cfg.margin_m
    hi = pos[:, :2].max(axis=0) + cfg.margin_m
    xs = np.arange(lo[0], hi[0] + 1e-9, cfg.grid_step_xy_m)
    ys = np.arange(lo[1], hi[1] + 1e-9, cfg.grid_step_xy_m)
    zs = -np.arange(cfg.z_min_depth_m, cfg.z_max_depth_m + 1e-9, cfg.grid_step_z_m)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    return xs, ys, zs, np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)


def solve_tdoa(
    pos: np.ndarray,
    pairs: list[tuple[int, int]],
    tau: np.ndarray,
    sigma: np.ndarray,
    cfg: TdoaConfig,
) -> TdoaSolution:
    """Grid posterior (marginalised over v) followed by Gauss-Newton refinement."""
    I, J = _pairs_arrays(pairs)
    v0, sv = cfg.v_prior
    check_grid_budget(pos, len(pairs), cfg)
    xs, ys, zs, pts = _grid(pos, cfg)
    dist = np.linalg.norm(pts[:, None, :] - pos[None, :, :], axis=2)  # (M, N)
    dd = dist[:, I] - dist[:, J]  # (M, P)
    step = 0.5 * np.sqrt(2 * cfg.grid_step_xy_m**2 + cfg.grid_step_z_m**2)
    sig_eff = np.sqrt(sigma**2 + (step / v0) ** 2)

    v_grid = np.linspace(v0 - 2.5 * sv, v0 + 2.5 * sv, cfg.n_v)
    v_grid = v_grid[v_grid > 0.2 * v0]
    logpv = -0.5 * ((v_grid - v0) / sv) ** 2
    logpv -= logsumexp(logpv)
    ll = np.empty((pts.shape[0], len(v_grid)))
    for k, v in enumerate(v_grid):
        r = (tau[None, :] - dd / v) / sig_eff[None, :]
        ll[:, k] = -0.5 * np.sum(r * r, axis=1) + logpv[k]
    logpost = logsumexp(ll, axis=1)
    logpost -= logsumexp(logpost)
    post = np.exp(logpost)
    k0 = int(np.argmax(post))
    x0 = np.array([*pts[k0], v_grid[int(np.argmax(ll[k0]))]])

    lo = np.array([xs[0], ys[0], zs[-1], max(v0 - 4 * sv, 0.2 * v0)])
    hi = np.array([xs[-1], ys[-1], zs[0], v0 + 4 * sv])
    x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)

    def resid(th: np.ndarray) -> np.ndarray:
        r = th[:3]
        d = np.linalg.norm(pos - r, axis=1)
        m = (d[I] - d[J]) / th[3]
        return np.concatenate([(tau - m) / sigma, [(th[3] - v0) / sv]])

    def jac(th: np.ndarray) -> np.ndarray:
        r = th[:3]
        d = np.linalg.norm(pos - r, axis=1)
        u = (r - pos) / np.maximum(d, 1e-12)[:, None]
        Jm = np.zeros((len(I) + 1, 4))
        Jm[:-1, :3] = -(u[I] - u[J]) / (th[3] * sigma[:, None])
        Jm[:-1, 3] = (d[I] - d[J]) / (th[3] ** 2 * sigma)
        Jm[-1, 3] = 1.0 / sv
        return Jm

    sol = least_squares(resid, x0, jac=jac, bounds=(lo, hi), method="trf", xtol=1e-12, ftol=1e-12, gtol=1e-12)
    th = sol.x
    Jm = jac(th)
    H = Jm.T @ Jm
    cond = float(np.linalg.cond(H))
    cov4 = np.linalg.pinv(H)
    r_pairs = resid(th)[:-1]
    chi2 = float(np.sum(r_pairs**2))
    dof = max(len(I) - 3, 1)
    infl = max(1.0, chi2 / dof) * cfg.cov_inflation
    cov = cov4[:3, :3] * infl

    # probability cloud: smallest set of voxels holding `cloud_mass`, thinned to max points
    order = np.argsort(post)[::-1]
    csum = np.cumsum(post[order])
    keep = order[: int(np.searchsorted(csum, cfg.cloud_mass)) + 1]
    keep = keep[: cfg.cloud_max_points]
    w = post[keep]
    cloud = {
        "points_m": pts[keep].round(3).tolist(),
        "weights": (w / w.sum()).tolist(),
        "mass_covered": float(w.sum()),
        "voxel_m": [cfg.grid_step_xy_m, cfg.grid_step_xy_m, cfg.grid_step_z_m],
        "peak_m": [float(v) for v in pts[k0]],
    }
    return TdoaSolution(
        position=th[:3].copy(),
        velocity=float(th[3]),
        covariance=cov,
        chi2=chi2,
        dof=dof,
        converged=bool(sol.success),
        cond=cond,
        cloud=cloud,
        grid_peak=pts[k0].copy(),
    )


def credible_ellipsoid(cov: np.ndarray, level: float = 0.90) -> dict:
    """Ellipsoid {x : (x-mu)^T cov^-1 (x-mu) <= chi2_3(level)} as semi-axes and rotation."""
    from scipy.stats import chi2 as chi2d

    w, V = np.linalg.eigh(cov)
    w = np.maximum(w, 0.0)
    k = float(chi2d.ppf(level, 3))
    return {
        "level": level,
        "semi_axes_m": [float(np.sqrt(k * v)) for v in w],
        "axes_directions": V.T.round(6).tolist(),
        "mahalanobis_threshold": k,
    }


def mahalanobis_sq(estimate: np.ndarray, truth: np.ndarray, cov: np.ndarray) -> float:
    d = np.asarray(truth) - np.asarray(estimate)
    return float(d @ np.linalg.pinv(cov) @ d)
