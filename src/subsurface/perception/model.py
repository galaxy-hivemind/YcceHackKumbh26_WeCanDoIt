"""Small CNN in plain NumPy (inference) with a checksummed ``.npz`` weight file (``allow_pickle=False``).

Architecture (32x32 RGB patch): 3 x [conv3x3 + ReLU + maxpool2] (12, 24, 48 channels) -> global average -> two
linear heads: ``defects`` (multi-label, sigmoid) and ``material`` (softmax). Trained with torch
(``scripts/train_perception.py``);
the weights are exported as arrays and the forward pass here is checked against torch in a test.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from .. import errors as E

PATCH = 32
DEFECTS = ("crack", "spalling", "exposed_rebar", "corrosion_stain", "efflorescence")
MATERIALS = ("concrete", "masonry", "steel", "timber")
CHANNELS = (12, 24, 48)
MODEL_PATH = Path(__file__).resolve().parents[3] / "models" / "perception_v1.npz"
MEAN, STD = 0.5, 0.25
_ARRAYS = ("c1w", "c1b", "c2w", "c2b", "c3w", "c3b", "dw", "db", "mw", "mb")


def _bad(msg: str, code: str = E.BAD_PARAMETER) -> E.InputValidationError:
    return E.InputValidationError(msg, code=code)


def preprocess(patches_u8: np.ndarray) -> np.ndarray:
    """(N, 32, 32, 3) uint8 -> (N, 3, 32, 32) float32, normalised."""
    x = patches_u8.astype(np.float32) / 255.0
    return np.ascontiguousarray(((x - MEAN) / STD).transpose(0, 3, 1, 2))


def _conv(x: np.ndarray, w: np.ndarray, b: np.ndarray) -> np.ndarray:
    n, c, h, wd = x.shape
    xp = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)))
    win = np.lib.stride_tricks.sliding_window_view(xp, (3, 3), axis=(2, 3))  # (n, c, h, w, 3, 3)
    return np.einsum("nchwij,ocij->nohw", win, w, optimize=True) + b[None, :, None, None]


def _pool(x: np.ndarray) -> np.ndarray:
    n, c, h, w = x.shape
    return x.reshape(n, c, h // 2, 2, w // 2, 2).max(axis=(3, 5))


class Perceiver:
    def __init__(self, arrays: dict[str, np.ndarray], meta: dict):
        self.a = {k: np.asarray(arrays[k], dtype=np.float32) for k in _ARRAYS}
        self.meta = meta
        self.t_def = float(meta.get("temperature_defects", 1.0))
        self.t_mat = float(meta.get("temperature_material", 1.0))
        if not (0.05 <= self.t_def <= 20 and 0.05 <= self.t_mat <= 20):
            raise _bad("model temperatures out of range", E.BAD_FILE_FORMAT)

    def logits(self, patches_u8: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        a = self.a
        x = preprocess(patches_u8)
        for k in ("c1", "c2", "c3"):
            x = _pool(np.maximum(_conv(x, a[k + "w"], a[k + "b"]), 0.0))
        g = x.mean(axis=(2, 3))
        return g @ a["dw"].T + a["db"], g @ a["mw"].T + a["mb"]

    def predict(self, patches_u8: np.ndarray) -> dict[str, np.ndarray]:
        """Calibrated probabilities: defects (N, 5) sigmoid(logit / T), material (N, 4) softmax(logit / T)."""
        ld, lm = self.logits(patches_u8)
        pd = 1.0 / (1.0 + np.exp(-np.clip(ld / self.t_def, -40, 40)))
        z = lm / self.t_mat
        z = z - z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return {
            "defects": pd,
            "material": e / e.sum(axis=1, keepdims=True),
            "logits_defects": ld,
            "logits_material": lm,
        }

    def checksum(self) -> str:
        h = hashlib.sha256()
        for k in _ARRAYS:
            h.update(np.ascontiguousarray(self.a[k]).tobytes())
        return h.hexdigest()


def save(path: Path, arrays: dict[str, np.ndarray], meta: dict) -> str:
    p = Perceiver(arrays, meta)
    digest = p.checksum()
    payload = {k: np.asarray(arrays[k], dtype=np.float32) for k in _ARRAYS}
    payload["temperature_defects"] = np.float32(meta.get("temperature_defects", 1.0))
    payload["temperature_material"] = np.float32(meta.get("temperature_material", 1.0))
    payload["sha256"] = np.array(digest)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, **payload)
    return digest


def load(path: Path = MODEL_PATH) -> Perceiver:
    if not path.is_file():
        raise _bad("the perception model file is missing (run scripts/train_perception.py)", E.MODEL_MISSING)
    z = np.load(path, allow_pickle=False)
    try:
        arrays = {k: z[k] for k in _ARRAYS}
        meta = {
            "temperature_defects": float(z["temperature_defects"]),
            "temperature_material": float(z["temperature_material"]),
        }
        stored = str(z["sha256"])
    except KeyError as ex:
        raise _bad(f"perception model file is incomplete: {ex}", E.BAD_FILE_FORMAT) from ex
    shapes = {
        "c1w": (CHANNELS[0], 3, 3, 3),
        "c2w": (CHANNELS[1], CHANNELS[0], 3, 3),
        "c3w": (CHANNELS[2], CHANNELS[1], 3, 3),
        "dw": (len(DEFECTS), CHANNELS[2]),
        "mw": (len(MATERIALS), CHANNELS[2]),
    }
    for k, s in shapes.items():
        if arrays[k].shape != s:
            raise _bad(f"perception model array {k} has shape {arrays[k].shape}, expected {s}", E.BAD_FILE_FORMAT)
    if any(not np.isfinite(arrays[k]).all() for k in _ARRAYS):
        raise _bad("perception model contains non-finite weights", E.BAD_FILE_FORMAT)
    p = Perceiver(arrays, meta)
    if p.checksum() != stored:
        raise _bad("perception model checksum mismatch (file changed or corrupted)", E.BAD_FILE_FORMAT)
    return p
