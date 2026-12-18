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

MAX_PATCHES = 192
MIN_PATCHES = 4
DEFAULT_THRESHOLD = 0.70
MIN_THRESHOLD = 0.55
# Measured on held-out CODEBRIM patches (docs/quality/eval_perception.json): recall of every defect class is below 0.5,
# so "not seen" is never evidence of absence and no "none" / False value is suggested. The material head, trained on
# simulated patches only, called real concrete steel in about a quarter of patches with high confidence, so material is
# never filled from a photo either (MATERIAL_TRUSTED stays False until it is validated on real material photos).
MATERIAL_TRUSTED = False
# Whole-photo rule, chosen on the CODEBRIM tuning photos and scored once on the test photos
# (docs/quality/eval_perception_images.json): a defect is 'present' when at least K tiles (for a photo of about 150
# tiles) have a calibrated probability >= TILE_THRESHOLD. The confidence shown is the MEASURED photo-level precision of
# that rule on the held-out test photos (the tile probability would overstate it). Classes without an entry are never
# suggested from a photo.
PRESENCE_MIN_TILES = {"spalling": 5, "exposed_rebar": 5, "corrosion_stain": 1}
PHOTO_PRECISION = {"spalling": 0.7568, "exposed_rebar": 0.8043, "corrosion_stain": 0.7789}
REFERENCE_TILES = 150
# The rule was measured on photos of about 150 tiles. Photos with far fewer or more tiles are outside what was measured.
MIN_MEASURED_TILES = 75
MAX_MEASURED_TILES = 192
PHOTO_PRECISION_CI95 = {"spalling": (0.65, 0.84), "exposed_rebar": (0.67, 0.89), "corrosion_stain": (0.69, 0.85)}
TILE_THRESHOLD = 0.70
AREA_SEVERE = 0.25  # share of patches showing spalling / corrosion that is called 'severe' / 'heavy' (assumption)
DOMAIN_GAP = (
    "Trained on concrete-bridge defect photos and simulated rubble patches; not validated on collapsed buildings. "
    "Material was learned from simulated patches only. The shown precision was measured on bridge photos where about "
    "half of the photos had each defect, so it will differ in the field."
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


def presence(pd: np.ndarray, name: str) -> tuple[bool, float, float]:
    """Whole-photo rule: (present, measured photo-level precision, share of tiles positive). pd is (n_tiles, 5)."""
    k = PRESENCE_MIN_TILES.get(name)
    if k is None:
        return False, 0.0, 0.0
    n = len(pd)
    n_pos = int((pd[:, DEFECTS.index(name)] >= TILE_THRESHOLD).sum())
    return n_pos >= max(1, round(k * n / REFERENCE_TILES)), PHOTO_PRECISION[name], n_pos / n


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

    n_tiles = len(pd)
    in_range = MIN_MEASURED_TILES <= n_tiles <= MAX_MEASURED_TILES
    if not in_range:
        out["message"] = (
            f"This photo gave {n_tiles} tiles; the rule was only measured for {MIN_MEASURED_TILES} to "
            f"{MAX_MEASURED_TILES} tiles (a photo of the whole surface at normal distance). Nothing is suggested."
        )

    def ci_text(name):
        lo, hi = PHOTO_PRECISION_CI95[name]
        return (
            f"measured precision on bridge test photos {PHOTO_PRECISION[name]:.2f} (95% interval {lo:.2f} to {hi:.2f})"
        )

    def ask(field, p, why):
        out["suggestions"].append(
            {
                "field": field,
                "value": None,
                "confidence": round(float(p), 3),
                "band": band(p),
                "status": "ask_the_soldier",
                "note": why,
            }
        )

    unseen = (
        "not detected with enough confidence. This is NOT evidence that there is none: on held-out real photos the "
        "model "
        "misses most defects. Ask the soldier."
    )
    ask("crack_pattern", 0.0, unseen + " Cracks are not detected from photos at all (tiles lose thin lines).")
    for name, field, levels in (
        ("spalling", "spalling", ("minor", "severe")),
        ("corrosion_stain", "corrosion", ("light", "heavy")),
    ):
        here, conf, frac = presence(pd, name)
        if in_range and here and conf >= threshold:
            lvl = levels[1] if frac >= AREA_SEVERE else levels[0]
            note = (
                f"{ci_text(name)}. {frac:.0%} of tiles positive; severity from area share (assumed "
                f"{AREA_SEVERE:.0%} cut-off): a small area can hide severe local damage, confirm it"
            )
            out["suggestions"].append(_item(field, lvl, conf, threshold, note))
        else:
            ask(field, conf if here else 0.0, unseen)
    here, conf, _ = presence(pd, "exposed_rebar")
    if in_range and here and conf >= threshold:
        out["suggestions"].append(
            _item(
                "exposed_rebar",
                True,
                conf,
                threshold,
                f"rebar-like structure in several tiles; {ci_text('exposed_rebar')}",
            )
        )
    else:
        ask("exposed_rebar", conf if here else 0.0, unseen)
    mm = pm.mean(axis=0)
    j = int(mm.argmax())
    out["material_guess"] = {"value": MATERIALS[j], "confidence": round(float(mm[j]), 3)}
    if MATERIAL_TRUSTED:
        out["suggestions"].append(
            _item("material", MATERIALS[j], float(mm[j]), threshold, "material learned from simulated patches")
        )
    else:
        ask(
            "material",
            mm[j],
            f"guess: {MATERIALS[j]}, but the material head was trained on simulated patches only and mislabels real "
            "concrete; not filled. Ask the soldier.",
        )
    out["message"] = (
        out.get("message")
        or "Suggestions are below; anything not detected with enough confidence is left empty for a person."
    )
    return out
