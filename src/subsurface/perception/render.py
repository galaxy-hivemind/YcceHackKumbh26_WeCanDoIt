"""Our own renderer of simulated rubble-surface patches with exact labels (ITERATION_010).

Plain NumPy, seeded, no files. Textures are crude stand-ins (concrete grain, brick courses, brushed steel, timber
grain) plus cracks, spalling, exposed rebar, corrosion stains and efflorescence. They are NOT photographs: a model
trained only on these learns our renderer. Degradations (blur, dust, low light, sensor noise) are applied separately.
"""

from __future__ import annotations

import numpy as np

from .model import DEFECTS, MATERIALS, PATCH

BASE = {"concrete": (150, 150, 145), "masonry": (165, 95, 75), "steel": (110, 120, 135), "timber": (140, 100, 60)}


def _noise(rng, n=PATCH, scale=1, amp=18.0):
    base = rng.normal(0, amp, (n // scale + 1, n // scale + 1))
    if scale > 1:
        base = np.kron(base, np.ones((scale, scale)))[:n, :n]
    return base[:n, :n]


def _texture(rng, material: str) -> np.ndarray:
    img = np.zeros((PATCH, PATCH, 3), np.float32)
    col = np.array(BASE[material], np.float32) * rng.uniform(0.8, 1.15)
    img += col
    img += (_noise(rng, scale=1, amp=10) + _noise(rng, scale=4, amp=12))[..., None]
    yy, xx = np.mgrid[0:PATCH, 0:PATCH]
    if material == "masonry":
        row = rng.integers(7, 10)
        off = rng.integers(0, row)
        mortar = ((yy + off) % row < 1) | (((xx + (yy + off) // row * 6) % 14) < 1)
        img[mortar] = np.array([190, 185, 175], np.float32) + rng.normal(0, 6, 3)
    elif material == "steel":
        img += (np.sin(yy * rng.uniform(0.5, 1.5)) * 6)[..., None]
        img[..., 2] += 8
    elif material == "timber":
        ang = rng.uniform(-0.3, 0.3)
        img += (np.sin((xx * np.cos(ang) + yy * np.sin(ang)) * rng.uniform(0.7, 1.4)) * 14)[..., None]
        img[..., 0] += 8
    return img


def _polyline(rng, n_seg=6):
    p = rng.uniform(0, PATCH, 2)
    ang = rng.uniform(0, 2 * np.pi)
    pts = [p.copy()]
    for _ in range(n_seg):
        ang += rng.normal(0, 0.5)
        p = p + 6 * np.array([np.cos(ang), np.sin(ang)])
        pts.append(p.copy())
    return np.array(pts)


def _draw_line(img, pts, width, colour):
    yy, xx = np.mgrid[0:PATCH, 0:PATCH]
    for a, b in zip(pts[:-1], pts[1:], strict=False):
        d = b - a
        L = max(float(d @ d), 1e-6)
        t = np.clip(((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / L, 0, 1)
        dist = np.hypot(xx - (a[0] + t * d[0]), yy - (a[1] + t * d[1]))
        m = dist < width
        img[m] = 0.35 * img[m] + 0.65 * np.array(colour, np.float32)


def _blob(rng, scale=7.0):
    yy, xx = np.mgrid[0:PATCH, 0:PATCH]
    cy, cx = rng.uniform(8, 24, 2)
    r = scale * rng.uniform(0.8, 1.6)
    wob = _noise(rng, scale=4, amp=1.0)
    return (np.hypot(yy - cy, xx - cx) + 3 * wob) < r


def render_patch(rng: np.random.Generator, material: str, defects: dict[str, bool]) -> np.ndarray:
    img = _texture(rng, material)
    if defects.get("corrosion_stain"):
        m = _blob(rng, 9)
        img[m] = 0.45 * img[m] + 0.55 * np.array([150, 75, 30], np.float32)
    if defects.get("efflorescence"):
        m = _blob(rng, 8)
        img[m] = 0.4 * img[m] + 0.6 * np.array([225, 225, 220], np.float32)
    if defects.get("spalling"):
        m = _blob(rng, 9)
        img[m] = np.array([120, 118, 110], np.float32) + _noise(rng, scale=2, amp=28)[m][:, None]
    if defects.get("exposed_rebar"):
        y0 = rng.integers(8, 24)
        for k in range(rng.integers(1, 3)):
            yy = int(np.clip(y0 + 8 * k, 1, PATCH - 3))
            img[yy : yy + 2, :] = np.array([60, 45, 40], np.float32) + rng.normal(0, 5, 3)
            img[yy - 1 : yy, :] = np.array([140, 80, 40], np.float32)
    if defects.get("crack"):
        for _ in range(rng.integers(1, 3)):
            _draw_line(img, _polyline(rng), rng.uniform(0.6, 1.4), (35, 35, 38))
    return np.clip(img, 0, 255)


def degrade(img: np.ndarray, kind: str, rng: np.random.Generator) -> np.ndarray:
    """kind: clean | blur | dust | dark. Applied to float (H, W, 3) 0..255."""
    out = img.astype(np.float32)
    if kind == "blur":
        k = np.array([1, 4, 6, 4, 1], np.float32) / 16
        for _ in range(2):
            for ax in (0, 1):
                out = np.apply_along_axis(lambda v: np.convolve(np.pad(v, 2, mode="edge"), k, mode="valid"), ax, out)
    elif kind == "dust":
        out = 0.6 * out + 0.4 * np.array([175, 165, 150], np.float32) + rng.normal(0, 7, out.shape)
    elif kind == "dark":
        out = 0.30 * out + rng.normal(0, 3, out.shape)
    elif kind != "clean":
        raise ValueError(f"unknown degradation '{kind}'")
    return np.clip(out, 0, 255)


def make_set(n: int, seed: int, kind: str = "clean") -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """n patches: (uint8 (n,32,32,3), defect labels (n,5) float, material index (n,))."""
    rng = np.random.default_rng(seed)
    X = np.zeros((n, PATCH, PATCH, 3), np.uint8)
    Y = np.zeros((n, len(DEFECTS)), np.float32)
    M = np.zeros(n, np.int64)
    for i in range(n):
        mi = int(rng.integers(0, len(MATERIALS)))
        mat = MATERIALS[mi]
        d = {}
        for k in DEFECTS:
            if k == "spalling" and mat in ("steel", "timber"):
                d[k] = False  # a concrete/masonry effect
                continue
            if k == "exposed_rebar" and mat in ("steel", "timber"):
                d[k] = False
                continue
            d[k] = bool(rng.random() < 0.22)
        X[i] = degrade(render_patch(rng, mat, d), kind, rng).astype(np.uint8)
        Y[i] = [float(d[k]) for k in DEFECTS]
        M[i] = mi
    return X, Y, M
