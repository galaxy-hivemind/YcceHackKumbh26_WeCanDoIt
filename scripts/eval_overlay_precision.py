#!/usr/bin/env python3
"""Overlay reliability on CODEBRIM (ITERATION_014): how often a shaded tile overlaps an annotated defect of that class.

For every photo of the chosen split (default: the held-out TEST split, scored once) the photo is scaled to 480 px, cut into
32 x 32 tiles, strided exactly as the browser does (`service.stride_ids`), and scored. A tile is SHADED when the photo is
usable and in range (75..192 tiles), the whole-photo rule fired for the class (`service.presence`) and the tile probability is
at least TILE_THRESHOLD. A shaded tile is CORRECT when one annotated box of the same class covers at least 50 % of the tile
(strict; the training-label rule); the lenient variant counts any overlap. Intervals resample whole photos (seeded
bootstrap) because tiles of one photo are correlated. 'Weak hits' are tiles at or above the threshold in photos where the
rule did NOT fire (never drawn): their precision is reported to justify not drawing them. CODEBRIM boxes are coarse, so
overlap is a rough proxy. The model, thresholds and rule are not touched.

Usage: uv run python scripts/eval_overlay_precision.py [--split tune|test] [--out docs/quality/eval_overlay.json]
The tune split is for a dry run; the test split must be scored once and its result written verbatim.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import extract_codebrim as X  # noqa: E402

from subsurface.perception import model as M  # noqa: E402
from subsurface.perception import service as S  # noqa: E402

ROOT = Path("data/cache/codebrim_raw/original_dataset")
CLASSES = ("spalling", "exposed_rebar", "corrosion_stain")
P = X.PATCH


def photo(iid: int):
    """tiles (n, 32, 32, 3), grid ids, cols, rows, and per-class (strict, any-overlap) truth per examined tile."""
    img = Image.open(ROOT / "images" / f"image_{iid:07d}.jpg")
    w0, h0 = img.size
    img.draft("RGB", (w0 // 2, h0 // 2))
    k = X.MAX_LONG_SIDE / max(w0, h0)
    w, h = max(P, round(w0 * k)), max(P, round(h0 * k))
    arr = np.asarray(img.convert("RGB").resize((w, h), Image.BOX))
    cols, rows = w // P, h // P
    total = cols * rows
    ids = S.stride_ids(total, min(total, S.MAX_PATCHES))
    boxes = X.parse_boxes((ROOT / "annotations" / f"image_{iid:07d}.xml").read_bytes())
    tiles = np.stack([arr[(t // cols) * P : (t // cols) * P + P, (t % cols) * P : (t % cols) * P + P] for t in ids])
    strict = np.zeros((len(ids), 5), bool)
    lenient = np.zeros((len(ids), 5), bool)
    for n, t in enumerate(ids):
        x0, y0 = (t % cols) * P, (t // cols) * P
        for (bx0, by0, bx1, by1), lab in boxes:
            bx0, by0, bx1, by1 = bx0 * k, by0 * k, bx1 * k, by1 * k
            cov = max(0.0, min(x0 + P, bx1) - max(x0, bx0)) * max(0.0, min(y0 + P, by1) - max(y0, by0)) / (P * P)
            strict[n] |= (lab >= 0.5) & (cov >= 0.5)
            lenient[n] |= (lab >= 0.5) & (cov > 0)
    return tiles, total, strict, lenient


def ratio_ci(num: np.ndarray, den: np.ndarray, seed: int = 0, b: int = 2000):
    """Photo-clustered bootstrap interval of sum(num)/sum(den)."""
    rng = np.random.default_rng(seed)
    n = len(num)
    vals = []
    for _ in range(b):
        i = rng.integers(0, n, n)
        d = den[i].sum()
        if d > 0:
            vals.append(num[i].sum() / d)
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)] if vals else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("tune", "test"), default="test")
    ap.add_argument(
        "--out",
        default=None,
        help="default: docs/quality/eval_overlay.json (test) or data/cache/eval_overlay_tune.json",
    )
    ap.add_argument("--force", action="store_true", help="overwrite an existing result file")
    a = ap.parse_args()
    if a.out is None:
        a.out = "docs/quality/eval_overlay.json" if a.split == "test" else "data/cache/eval_overlay_tune.json"
    if Path(a.out).exists() and not a.force:
        sys.exit(f"{a.out} exists: the test split is scored once. Use --force only to deliberately replace a result.")
    want = {"tune": 1, "test": 2}[a.split]
    z = np.load("data/cache/codebrim_patches.npz", allow_pickle=False)
    ids = sorted(int(i) for i in np.unique(z["image_id"][z["split"] == want]))
    assert all(X.split_of(i) == want for i in ids)
    model = M.load()
    d = {n: M.DEFECTS.index(n) for n in CLASSES}
    rec = {
        n: {"shaded": [], "ok": [], "ok_len": [], "weak": [], "weak_ok": [], "truth": [], "truth_shaded": []}
        for n in CLASSES
    }
    n_range = 0
    for iid in ids:
        tiles, total, strict, lenient = photo(iid)
        in_range = S.MIN_MEASURED_TILES <= len(tiles) <= S.MAX_MEASURED_TILES
        n_range += in_range
        pd = model.predict(tiles)["defects"]
        for n in CLASSES:
            j = d[n]
            fired = in_range and S.presence(pd, n)[0]
            hit = pd[:, j] >= S.TILE_THRESHOLD
            r = rec[n]
            shaded = hit if fired else np.zeros_like(hit)
            weak = hit if (in_range and not fired) else np.zeros_like(hit)
            r["shaded"].append(int(shaded.sum()))
            r["ok"].append(int((shaded & strict[:, j]).sum()))
            r["ok_len"].append(int((shaded & lenient[:, j]).sum()))
            r["weak"].append(int(weak.sum()))
            r["weak_ok"].append(int((weak & strict[:, j]).sum()))
            r["truth"].append(int(strict[:, j].sum()))
            r["truth_shaded"].append(int((shaded & strict[:, j]).sum()))
    out = {
        "split": a.split,
        "n_photos": len(ids),
        "n_photos_in_range": int(n_range),
        "tile_threshold": S.TILE_THRESHOLD,
        "rule": "tile shaded if photo usable-by-range, whole-photo rule fired, tile probability >= tile_threshold",
        "truth": "same-class annotated box covers >= 50% of the tile (strict); any overlap (lenient)",
        "caveat": "CODEBRIM boxes are coarse; overlap is a rough proxy. Bridge photos only; not collapsed buildings.",
        "classes": {},
    }
    for n in CLASSES:
        r = {k: np.array(v) for k, v in rec[n].items()}
        sh = int(r["shaded"].sum())
        e = {
            "n_shaded_tiles": sh,
            "n_photos_with_shading": int((r["shaded"] > 0).sum()),
            "overlay_precision": round(float(r["ok"].sum() / sh), 4) if sh else None,
            "overlay_precision_ci95": ratio_ci(r["ok"], r["shaded"]) if sh else None,
            "overlay_precision_lenient": round(float(r["ok_len"].sum() / sh), 4) if sh else None,
            "overlay_recall": round(float(r["truth_shaded"].sum() / r["truth"].sum()), 4) if r["truth"].sum() else None,
            "n_annotated_tiles": int(r["truth"].sum()),
            "weak_hits": {
                "n_tiles": int(r["weak"].sum()),
                "precision": round(float(r["weak_ok"].sum() / r["weak"].sum()), 4) if r["weak"].sum() else None,
            },
        }
        out["classes"][n] = e
    Path(a.out).write_text(json.dumps(out, indent=1))
    print(json.dumps(out["classes"], indent=1))


if __name__ == "__main__":
    main()
