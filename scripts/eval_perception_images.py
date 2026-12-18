#!/usr/bin/env python3
"""Whole-photo evaluation of the perception model on CODEBRIM (ITERATION_010): the way the app really uses it.

Each held-out photo is scaled to 480 px, cut into up to 192 evenly strided 32 x 32 tiles (as the browser does) and scored.
A photo counts as 'defect present' when at least K tiles have a calibrated probability >= the sheet threshold (0.7).
K is chosen on the TUNING photos (smallest K whose photo-level precision is >= 0.70 for the class); the TEST photos are
then scored once. Classes that never reach that precision are not suggested from photos at all. Truth: the photo has at
least one annotated box of that class (annotation may be incomplete: false positives can be missed defects).

Usage: uv run python scripts/eval_perception_images.py   (needs the unzipped CODEBRIM images and models/perception_v1.npz)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import extract_codebrim as X  # noqa: E402

from subsurface.perception import calibration as C  # noqa: E402
from subsurface.perception import model as M  # noqa: E402
from subsurface.perception import service as S  # noqa: E402

ROOT = Path("data/cache/codebrim_raw/original_dataset")
THR = S.DEFAULT_THRESHOLD
KS = (1, 2, 3, 5, 8, 12, 20)
MIN_PRECISION = 0.70


def photo_tiles(iid: int) -> np.ndarray:
    img = Image.open(ROOT / "images" / f"image_{iid:07d}.jpg")
    w0, h0 = img.size
    img.draft("RGB", (w0 // 2, h0 // 2))
    k = X.MAX_LONG_SIDE / max(w0, h0)
    im = np.asarray(img.convert("RGB").resize((max(32, round(w0 * k)), max(32, round(h0 * k))), Image.BOX))
    cols, rows = im.shape[1] // 32, im.shape[0] // 32
    t = np.stack([im[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] for r in range(rows) for c in range(cols)])
    return t[np.linspace(0, len(t) - 1, min(len(t), S.MAX_PATCHES)).astype(int)]


def collect(model, ids):
    P, Y = [], []
    for iid in ids:
        boxes = X.parse_boxes((ROOT / "annotations" / f"image_{iid:07d}.xml").read_bytes())
        Y.append(np.max([b[1] for b in boxes], axis=0))
        P.append(model.predict(photo_tiles(iid))["defects"])
    return P, np.array(Y)


def counts(P, Y, j, k):
    pred = np.array([(p[:, j] >= THR).sum() >= k for p in P])
    y = Y[:, j] >= 0.5
    return {
        "k": k,
        "tp": int((pred & y).sum()),
        "fp": int((pred & ~y).sum()),
        "fn": int((~pred & y).sum()),
        "tn": int((~pred & ~y).sum()),
    }


def main():
    model = M.load()
    z = np.load("data/cache/codebrim_patches.npz", allow_pickle=False)
    out = {"threshold": THR, "min_precision": MIN_PRECISION, "classes": {}}
    ids = {n: sorted(int(i) for i in np.unique(z["image_id"][z["split"] == s])) for s, n in ((1, "tune"), (2, "test"))}
    data = {n: collect(model, ids[n]) for n in ids}
    out["n_photos"] = {n: len(v) for n, v in ids.items()}
    for j, name in enumerate(M.DEFECTS):
        sweep = []
        for k in KS:
            c = counts(*data["tune"], j, k)
            c["precision"] = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else None
            c["recall"] = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else None
            sweep.append(c)
        ok = [c for c in sweep if c["precision"] is not None and c["precision"] >= MIN_PRECISION and c["tp"] >= 5]
        chosen = min(ok, key=lambda c: c["k"])["k"] if ok else None
        entry = {"tune_sweep": sweep, "chosen_k": chosen}
        if chosen is not None:
            t = counts(*data["test"], j, chosen)
            n = t["tp"] + t["fp"] + t["fn"] + t["tn"]
            t["precision"] = t["tp"] / (t["tp"] + t["fp"]) if t["tp"] + t["fp"] else None
            t["recall"] = t["tp"] / (t["tp"] + t["fn"]) if t["tp"] + t["fn"] else None
            t["precision_ci95"] = [round(v, 3) for v in C.wilson(t["tp"], t["tp"] + t["fp"])]
            t["n"] = n
            entry["test"] = t
        out["classes"][name] = entry
    Path("docs/quality/eval_perception_images.json").write_text(json.dumps(out, indent=1))
    for name, e in out["classes"].items():
        print(name, "K", e["chosen_k"], e.get("test"))


if __name__ == "__main__":
    main()
