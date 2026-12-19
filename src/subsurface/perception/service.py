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


def stride_ids(total: int, take: int) -> list[int]:
    """Grid indices kept when `total` tiles are strided down to `take`: floor(k * total / take), integer arithmetic.

    The browser (`tilePatches` in frontend/src/photo.ts) uses the same rule; a shared fixture test pins both."""
    if not (1 <= take <= total):
        raise ValueError("need 1 <= take <= total")
    return [(k * total) // take for k in range(take)]


def presence(pd: np.ndarray, name: str) -> tuple[bool, float, float]:
    """Whole-photo rule: (present, measured photo-level precision, share of tiles positive). pd is (n_tiles, 5)."""
    k = PRESENCE_MIN_TILES.get(name)
    if k is None:
        return False, 0.0, 0.0
    n = len(pd)
    n_pos = int((pd[:, DEFECTS.index(name)] >= TILE_THRESHOLD).sum())
    return n_pos >= max(1, round(k * n / REFERENCE_TILES)), PHOTO_PRECISION[name], n_pos / n


MAX_GRID = 15  # 480 px long side / 32
OVERLAY_CLASSES = (("spalling", "spalling"), ("exposed_rebar", "exposed_rebar"), ("corrosion_stain", "corrosion"))
OVERLAY_CAVEAT = (
    "Unshaded does not mean undamaged. On held-out bridge photos the shaded tiles covered only about 21% to 34% of the "
    "tiles annotated as defects, so most defects were missed, and the model is not validated on collapsed buildings. "
    "Cracks are not detected from photos."
)
# Measured on the held-out CODEBRIM test photos by scripts/eval_overlay_precision.py (docs/quality/eval_overlay.json):
# share of SHADED tiles that overlap an annotated box of the same class (>= 50% of the tile); interval resamples photos.
# Pinned to the JSON by a test. Bridge photos only; CODEBRIM boxes are coarse.
OVERLAY_PRECISION = {
    "spalling": {"value": 0.7415, "ci95": (0.617, 0.831), "n_tiles": 2023, "n_photos": 73},
    "exposed_rebar": {"value": 0.8078, "ci95": (0.682, 0.898), "n_tiles": 1004, "n_photos": 45},
    "corrosion_stain": {"value": 0.6864, "ci95": (0.564, 0.787), "n_tiles": 1253, "n_photos": 95},
}


def validate_grid(cols, rows, ids, n: int) -> tuple[int, int, list[int]]:
    """Check the browser's tile grid description at the boundary (all strict integers, bounded, sorted, unique)."""

    def strict(v):
        return isinstance(v, int) and not isinstance(v, bool)

    if not (strict(cols) and strict(rows) and 1 <= cols <= MAX_GRID and 1 <= rows <= MAX_GRID):
        raise _bad(f"grid_cols and grid_rows must be whole numbers from 1 to {MAX_GRID}", E.BAD_PARAMETER)
    total = cols * rows
    if not isinstance(ids, (list, tuple)) or len(ids) > MAX_PATCHES or len(ids) != n:
        raise _bad("tile_ids must be a list with one entry per patch", E.SHAPE_MISMATCH)
    if n != min(total, MAX_PATCHES):
        raise _bad("the number of patches does not match the grid", E.SHAPE_MISMATCH)
    prev = -1
    for t in ids:
        if not strict(t) or not (0 <= t < total) or t <= prev:
            raise _bad("tile_ids must be whole numbers inside the grid, strictly increasing", E.BAD_PARAMETER)
        prev = t
    return cols, rows, list(ids)


def build_overlay(pd, grid, shown_reason: dict, tile_threshold: float = TILE_THRESHOLD) -> dict:
    """Per-tile hits of the classes the whole-photo rule accepted. `shown_reason[class]` is None when shown,
    otherwise the plain-language reason it is not. `pd` may be None (photo not scored): then nothing is listed."""
    cols, rows, ids = grid
    classes = []
    for cls, field in OVERLAY_CLASSES:
        j = DEFECTS.index(cls)
        # array comparison, as `presence` and the evaluation do (float32 against the threshold)
        hit_idx = [] if pd is None else np.flatnonzero(pd[:, j] >= tile_threshold).tolist()
        reason = shown_reason[cls]
        lo, hi = PHOTO_PRECISION_CI95[cls]
        tiles = (
            [
                {"id": ids[i], "row": ids[i] // cols, "col": ids[i] % cols, "p": round(float(pd[i, j]), 3)}
                for i in hit_idx
            ]
            if reason is None
            else []
        )
        op = OVERLAY_PRECISION[cls]
        classes.append(
            {
                "class": cls,
                "field": field,
                "shown": reason is None,
                "reason": reason or "shown: the whole-photo rule fired and the suggestion passed your threshold",
                "n_hits": len(hit_idx),
                "photo_precision": PHOTO_PRECISION[cls],
                "photo_precision_ci95": [lo, hi],
                "overlay_precision": {
                    "value": op["value"],
                    "ci95": list(op["ci95"]),
                    "n_tiles": op["n_tiles"],
                    "n_photos": op["n_photos"],
                },
                "tiles": tiles,
            }
        )
    return {
        "tile_px": PATCH,
        "grid_cols": cols,
        "grid_rows": rows,
        "n_examined": len(ids),
        "n_grid_cells": cols * rows,
        "tile_threshold": tile_threshold,
        "caveat": OVERLAY_CAVEAT,
        "classes": classes,
    }


def perceive(
    model: Perceiver,
    patches: np.ndarray,
    threshold: float = DEFAULT_THRESHOLD,
    gate: dict | None = None,
    grid: tuple[int, int, list[int]] | None = None,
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
        "overlay": None,
    }
    if grid is not None and len(grid[2]) != len(patches):
        raise _bad("tile_ids must have one entry per patch", E.SHAPE_MISMATCH)
    if not q["usable"]:
        if grid is not None:
            why = "the photo is not usable: " + "; ".join(q["reasons"])
            out["overlay"] = build_overlay(None, grid, {c: why for c, _ in OVERLAY_CLASSES})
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
    if grid is not None:
        status = {s["field"]: s["status"] for s in out["suggestions"]}
        reasons: dict = {}
        for cls, field in OVERLAY_CLASSES:
            here, conf, _ = presence(pd, cls)
            n_hits = int((pd[:, DEFECTS.index(cls)] >= TILE_THRESHOLD).sum())
            if not in_range:
                reasons[cls] = (
                    f"the photo gave {n_tiles} tiles; the rule was only measured for "
                    f"{MIN_MEASURED_TILES} to {MAX_MEASURED_TILES}"
                )
            elif cls not in PRESENCE_MIN_TILES or not here:
                need = max(1, round(PRESENCE_MIN_TILES[cls] * n_tiles / REFERENCE_TILES))
                reasons[cls] = f"{n_hits} tiles reached {TILE_THRESHOLD:.2f} but at least {need} are needed; not shown"
            elif status.get(field) != "suggested":
                reasons[cls] = f"the measured precision {conf:.2f} is below the minimum you set ({threshold:.2f})"
            else:
                reasons[cls] = None
        out["overlay"] = build_overlay(pd, grid, reasons)
    return out
