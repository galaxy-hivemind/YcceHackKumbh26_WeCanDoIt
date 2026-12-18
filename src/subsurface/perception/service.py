"""From patches to suggested sheet values (ITERATION_010 FR-4..FR-6).

Nothing below the confidence threshold is filled.
"""

from __future__ import annotations

import base64
import binascii

import numpy as np

from .. import errors as E
from . import quality
from .model import DEFECTS, MATERIALS, PATCH, Perceiver

MAX_PATCHES = 120
MIN_PATCHES = 4
DEFAULT_THRESHOLD = 0.70
MIN_THRESHOLD = 0.55
AREA_SEVERE = 0.25  # share of patches showing spalling / corrosion that is called 'severe' / 'heavy' (assumption)
DOMAIN_GAP = (
    "Trained on concrete-bridge defect photos and simulated rubble patches; not validated on collapsed buildings. "
    "Material was learned from simulated patches only."
)
NOTICE = "Suggestions only: a person confirms or overrides every value. " + DOMAIN_GAP


def _bad(msg: str, code: str = E.BAD_IMAGE) -> E.InputValidationError:
    return E.InputValidationError(msg, code=code)


def decode_patches(b64: str, n: int, size: int = PATCH) -> np.ndarray:
    """Strict base64 of n*size*size*3 raw RGB bytes -> (n, size, size, 3) uint8. Typed errors, no partial reads."""
    if isinstance(n, bool) or not isinstance(n, int) or not (MIN_PATCHES <= n <= MAX_PATCHES):
        raise _bad(f"n_patches must be a whole number from {MIN_PATCHES} to {MAX_PATCHES}")
    if size != PATCH:
        raise _bad(f"patches must be {PATCH} x {PATCH} pixels", E.SHAPE_MISMATCH)
    want = n * size * size * 3
    if not isinstance(b64, str) or len(b64) > (want * 4) // 3 + 8:
        raise _bad("pixel data is larger than n_patches says", E.FILE_TOO_LARGE)
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as ex:
        raise _bad("pixel data is not valid base64") from ex
    if len(raw) != want:
        raise _bad(f"pixel data has {len(raw)} bytes, expected {want}", E.SHAPE_MISMATCH)
    return np.frombuffer(raw, dtype=np.uint8).reshape(n, size, size, 3).copy()


def band(c: float) -> str:
    return "high" if c >= 0.85 else "medium" if c >= 0.7 else "low"


def _item(field, value, conf, thr, note, status=None):
    ok = conf >= thr
    return {
        "field": field,
        "value": value if ok else None,
        "confidence": round(float(conf), 3),
        "band": band(conf),
        "status": status or ("suggested" if ok else "ask_the_soldier"),
        "note": note if ok else f"below the {thr:.2f} confidence threshold: nothing filled, ask the soldier",
    }


def perceive(
    model: Perceiver, patches: np.ndarray, threshold: float = DEFAULT_THRESHOLD, gate: dict | None = None
) -> dict:
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not (MIN_THRESHOLD <= threshold <= 0.99)
    ):
        raise _bad(f"threshold must be between {MIN_THRESHOLD} and 0.99", E.BAD_PARAMETER)
    q = quality.check(patches, gate)
    out = {
        "quality": q,
        "threshold": float(threshold),
        "suggestions": [],
        "observations": [],
        "notice": NOTICE,
        "n_patches": int(len(patches)),
        "domain_gap": DOMAIN_GAP,
    }
    if not q["usable"]:
        out["message"] = "Photo not usable (" + "; ".join(q["reasons"]) + "). Nothing was filled; take another photo."
        return out
    pr = model.predict(patches)
    pd, pm = pr["defects"], pr["material"]
    k = min(3, len(pd))
    top = np.sort(pd, axis=0)[-k:].mean(axis=0)  # image-level score: mean of the three most positive patches
    mx = pd.max(axis=0)
    frac = (pd >= 0.5).mean(axis=0)
    d = {name: i for i, name in enumerate(DEFECTS)}

    def present_absent(name):
        i = d[name]
        return float(top[i]), float(1.0 - mx[i])

    pc, ac = present_absent("crack")
    if pc >= threshold:
        out["observations"].append(
            {
                "field": "crack",
                "text": f"A crack is likely present (confidence {pc:.2f}). Pattern and width are not estimated: "
                "measure them.",
                "confidence": round(pc, 3),
            }
        )
    else:
        out["suggestions"].append(_item("crack_pattern", "none", ac, threshold, "no crack seen in any patch"))
    for name, field, levels in (
        ("spalling", "spalling", ("minor", "severe")),
        ("corrosion_stain", "corrosion", ("light", "heavy")),
    ):
        i = d[name]
        p, a = present_absent(name)
        if p >= threshold:
            lvl = levels[1] if frac[i] >= AREA_SEVERE else levels[0]
            out["suggestions"].append(
                _item(
                    field,
                    lvl,
                    p,
                    threshold,
                    f"{frac[i]:.0%} of patches positive; severity from area share (assumed {AREA_SEVERE:.0%} cut-off)",
                )
            )
        else:
            out["suggestions"].append(_item(field, "none", a, threshold, "not seen in any patch"))
    p, a = present_absent("exposed_rebar")
    out["suggestions"].append(
        _item("exposed_rebar", True, p, threshold, "rebar-like structure seen")
        if p >= threshold
        else _item("exposed_rebar", False, a, threshold, "not seen in any patch")
    )
    pe, _ = present_absent("efflorescence")
    if pe >= threshold:
        out["observations"].append(
            {
                "field": "efflorescence",
                "text": "Efflorescence (white deposits) is likely present; the sheet has no field for it.",
                "confidence": round(pe, 3),
            }
        )
    mm = pm.mean(axis=0)
    j = int(mm.argmax())
    out["suggestions"].append(
        _item("material", MATERIALS[j], float(mm[j]), threshold, "material learned from simulated patches only")
    )
    out["message"] = "Suggestions are below; low-confidence ones are left empty for a person to fill."
    return out
