"""Image-quality gate (ITERATION_010 FR-4): blur, darkness and low contrast, computed from the patch tiling itself.

Below the thresholds the photo is 'not usable' and nothing is filled. Thresholds in ``GATE`` were set from the
CODEBRIM tuning images (real clean photos: 1st percentile of brightness 78, sharpness 23; 5th percentile of contrast
10.5) against degraded copies. Haze or dust lowers contrast only a little, so it is mostly NOT caught: they are
assumptions, not guarantees.
"""

from __future__ import annotations

import numpy as np

# max_noise_ratio: median over tiles of (mean absolute neighbour difference / standard deviation). Real CODEBRIM tiles:
# median 0.42, 99.9th percentile 0.95; independent noise: 1.13. A photo of noise or static is not a photo of a surface.
GATE = {"min_mean_luma": 60.0, "min_contrast_std": 8.0, "min_sharpness": 15.0, "max_noise_ratio": 0.9}


def luma(p: np.ndarray) -> np.ndarray:
    return 0.299 * p[..., 0] + 0.587 * p[..., 1] + 0.114 * p[..., 2]


def metrics(patches_u8: np.ndarray) -> dict[str, float]:
    g = luma(patches_u8.astype(np.float32))  # (N, H, W)
    lap = g[:, 1:-1, 1:-1] * 4 - g[:, :-2, 1:-1] - g[:, 2:, 1:-1] - g[:, 1:-1, :-2] - g[:, 1:-1, 2:]
    ratio = np.abs(np.diff(g, axis=2)).mean(axis=(1, 2)) / (g.std(axis=(1, 2)) + 1e-6)
    return {
        "noise_ratio": float(np.median(ratio)),
        "mean_luma": float(g.mean()),
        "contrast_std": float(g.std()),
        "sharpness": float(np.median(lap.reshape(len(g), -1).var(axis=1))),
    }


def check(patches_u8: np.ndarray, gate: dict | None = None) -> dict:
    gate = gate or GATE
    m = metrics(patches_u8)
    reasons = []
    if m["mean_luma"] < gate["min_mean_luma"]:
        reasons.append("too dark")
    if m["contrast_std"] < gate["min_contrast_std"]:
        reasons.append("too little contrast (dust, fog or a flat surface)")
    if m["sharpness"] < gate["min_sharpness"]:
        reasons.append("too blurry")
    if m["noise_ratio"] > gate.get("max_noise_ratio", 0.9):
        reasons.append("looks like noise, not a photograph of a surface")
    return {
        "usable": not reasons,
        "reasons": reasons,
        "metrics": {k: round(v, 2) for k, v in m.items()},
        "gate": dict(gate),
    }
