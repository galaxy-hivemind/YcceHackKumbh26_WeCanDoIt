"""NumPy-only logistic-regression knock detector (no pickle; weights are a small .npz).

Trained by ``scripts/train_detector.py`` on synthetic geometry + ESC-50 audio. The score is a model output on that
distribution, NOT a calibrated probability on real rubble recordings.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import errors as E
from .features import FEATURE_NAMES_V2 as FEATURE_NAMES

MODEL_PATH = Path(__file__).resolve().parents[3] / "models" / "knock_detector_v1.npz"
MAX_MODEL_BYTES = 64 * 1024


@dataclass
class Detector:
    mean: np.ndarray
    std: np.ndarray
    w: np.ndarray
    b: float
    threshold: float  # strict: zero false alarms on every tuning-fold decoy
    meta: dict
    threshold_sensitive: float = 0.5  # sensitive: at most ~2% false alarms on tuning-fold decoys (see eval report)
    # Thresholds per beam-strength bin (coherence fraction c = beam power / mean channel power). Weak beams score lower
    # for knocks AND clutter, so one global threshold (set by the worst strong clutter) throws away weak knocks.
    bin_edges: np.ndarray | None = None
    bin_strict: np.ndarray | None = None
    bin_sensitive: np.ndarray | None = None
    bin_recall: np.ndarray | None = None  # 'recall' mode: keeps ~95% of tuning-fold knocks, rejects only clear clutter

    def threshold_for(self, mode: str, c: float | None) -> float:
        if self.bin_edges is None or c is None:
            return {"strict": self.threshold, "sensitive": self.threshold_sensitive}.get(
                mode, 0.5 * self.threshold_sensitive
            )
        k = int(np.searchsorted(self.bin_edges, c, side="right"))
        tab = {"strict": self.bin_strict, "sensitive": self.bin_sensitive, "recall": self.bin_recall}[mode]
        return float((tab if tab is not None else self.bin_sensitive)[k])

    def score(self, x: np.ndarray) -> np.ndarray:
        z = (np.atleast_2d(x) - self.mean) / self.std
        return 1.0 / (1.0 + np.exp(-np.clip(z @ self.w + self.b, -30, 30)))

    def contributions(self, x: np.ndarray) -> dict[str, float]:
        z = (np.asarray(x) - self.mean) / self.std
        return {n: float(c) for n, c in zip(FEATURE_NAMES, z * self.w, strict=True)}

    def save(self, path: Path = MODEL_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        extra = (
            {}
            if self.bin_edges is None
            else {
                "bin_edges": self.bin_edges,
                "bin_strict": self.bin_strict,
                "bin_sensitive": self.bin_sensitive,
                "bin_recall": self.bin_recall if self.bin_recall is not None else self.bin_sensitive,
            }
        )
        np.savez(
            path,
            **extra,
            mean=self.mean,
            std=self.std,
            w=self.w,
            b=np.float64(self.b),
            threshold=np.float64(self.threshold),
            threshold_sensitive=np.float64(self.threshold_sensitive),
            names=np.array(FEATURE_NAMES),
            meta=np.array(str(self.meta)),
        )

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> Detector:
        try:
            if path.stat().st_size > MAX_MODEL_BYTES:
                raise E.InputValidationError("model file too large", code=E.FILE_TOO_LARGE)
            z = np.load(path, allow_pickle=False)
            names = [str(s) for s in z["names"]]
            mean, std, w = (np.asarray(z[k], float) for k in ("mean", "std", "w"))
            b, thr = float(z["b"]), float(z["threshold"])
            thr_s = float(z["threshold_sensitive"])
            edges = np.asarray(z["bin_edges"], float) if "bin_edges" in z.files else None
            b_st = np.asarray(z["bin_strict"], float) if edges is not None else None
            b_se = np.asarray(z["bin_sensitive"], float) if edges is not None else None
            b_re = np.asarray(z["bin_recall"], float) if edges is not None and "bin_recall" in z.files else b_se
            meta = {"info": str(z["meta"])[:2000]}
        except E.SubSurfaceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise E.InputValidationError("could not read detector model", code=E.BAD_FILE_FORMAT) from exc
        k = len(FEATURE_NAMES)
        if names != FEATURE_NAMES or mean.shape != (k,) or std.shape != (k,) or w.shape != (k,):
            raise E.InputValidationError("detector model does not match the feature set", code=E.BAD_FILE_FORMAT)
        if not (
            np.all(np.isfinite(mean))
            and np.all(np.isfinite(w))
            and np.all(std > 0)
            and np.isfinite(b)
            and 0.0 < thr < 1.0
            and 0.0 < thr_s <= thr
        ):
            raise E.InputValidationError("detector model has invalid values", code=E.BAD_FILE_FORMAT)
        if edges is not None and not (
            b_st.shape == b_se.shape == (len(edges) + 1,)
            and np.all(np.diff(edges) > 0)
            and np.all((b_st > 0) & (b_st < 1) & (b_se > 0) & (b_se <= b_st))
            and b_re.shape == b_se.shape
            and np.all((b_re > 0) & (b_re <= b_se))
        ):
            raise E.InputValidationError("detector model has invalid thresholds", code=E.BAD_FILE_FORMAT)
        return cls(mean, std, w, b, thr, meta, thr_s, edges, b_st, b_se, b_re)


def fit_logreg(X: np.ndarray, y: np.ndarray, l2: float = 1.0, iters: int = 60) -> Detector:
    """L2-regularised logistic regression by IRLS (Newton) on standardised features. Deterministic."""
    mean, std = X.mean(axis=0), X.std(axis=0) + 1e-9
    Z = (X - mean) / std
    A = np.hstack([Z, np.ones((len(Z), 1))])
    beta = np.zeros(A.shape[1])
    reg = l2 * np.eye(A.shape[1])
    reg[-1, -1] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(A @ beta, -30, 30)))
        g = A.T @ (p - y) + reg @ beta
        H = A.T @ (A * (p * (1 - p))[:, None]) + reg + 1e-9 * np.eye(len(beta))
        step = np.linalg.solve(H, g)
        beta -= step
        if np.max(np.abs(step)) < 1e-9:
            break
    return Detector(mean, std, beta[:-1], float(beta[-1]), 0.5, {"l2": l2, "n_train": int(len(y))})
