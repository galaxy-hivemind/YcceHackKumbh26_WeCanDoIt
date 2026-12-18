#!/usr/bin/env python3
"""Extract 32 x 32 training patches from CODEBRIM original images (ITERATION_010).

CODEBRIM is licensed for non-commercial use: the zip and the output stay under data/ (git-ignored), never committed.
Each photo is scaled so its longest side is MAX_LONG_SIDE pixels (the same scale the browser uses before tiling), cut into a
non-overlapping 32 x 32 grid and labelled from the annotated boxes: a tile takes the classes of every box that covers at
least half of the tile; a tile that touches a box but is covered less than half is skipped (ambiguous); a tile that touches
no box is background. Regions the annotators did not mark may contain defects (label noise, stated in the report).
Splits are by source-image id (hash), so tiles of one photo never sit in two splits.

Needs the images unzipped first (the zip has a zip64 offset quirk that Python's zipfile rejects; `unzip` copes):
  unzip -q data/raw/codebrim/CODEBRIM_original_images.zip 'original_dataset/*' -d data/cache/codebrim_raw
Usage: uv run python scripts/extract_codebrim.py
"""

from __future__ import annotations

import argparse
import hashlib
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

from subsurface.perception.model import PATCH

MAX_LONG_SIDE = 480
TAGS = ("Crack", "Spallation", "ExposedBars", "CorrosionStain", "Efflorescence")  # = model.DEFECTS order
MAX_DEFECT_TILES = 20
MAX_BG_TILES = 6


def split_of(image_id: int) -> int:
    h = int(hashlib.sha256(f"codebrim-{image_id}".encode()).hexdigest(), 16) % 100
    return 0 if h < 70 else 1 if h < 85 else 2


def parse_boxes(xml_bytes: bytes) -> list[tuple[tuple[float, float, float, float], np.ndarray]]:
    out = []
    for o in ET.fromstring(xml_bytes).iter("object"):
        bb = o.find("bndbox")
        d = o.find("Defect")
        if bb is None or d is None:
            continue
        box = tuple(float(bb.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax"))
        lab = np.array([float(d.findtext(t) or 0) for t in TAGS], np.float32)
        out.append((box, lab))
    return out


def tiles_for(img: Image.Image, boxes, rng, w0: int, h0: int):
    k = MAX_LONG_SIDE / max(w0, h0)
    w, h = max(PATCH, round(w0 * k)), max(PATCH, round(h0 * k))
    arr = np.asarray(img.resize((w, h), Image.BOX).convert("RGB"))
    sb = [((b[0] * k, b[1] * k, b[2] * k, b[3] * k), lab) for b, lab in boxes]
    defect, bg = [], []
    for ty in range(h // PATCH):
        for tx in range(w // PATCH):
            x0, y0 = tx * PATCH, ty * PATCH
            lab, touched, covered = np.zeros(len(TAGS), np.float32), False, False
            for (bx0, by0, bx1, by1), bl in sb:
                ix = max(0.0, min(x0 + PATCH, bx1) - max(x0, bx0))
                iy = max(0.0, min(y0 + PATCH, by1) - max(y0, by0))
                cov = ix * iy / (PATCH * PATCH)
                if cov > 0:
                    touched = True
                if cov >= 0.5:
                    covered = True
                    lab = np.maximum(lab, bl)
            patch = arr[y0 : y0 + PATCH, x0 : x0 + PATCH]
            if covered:
                defect.append((patch, lab))
            elif not touched:
                bg.append((patch, np.zeros(len(TAGS), np.float32)))
    rng.shuffle(defect)
    rng.shuffle(bg)
    return defect[:MAX_DEFECT_TILES] + bg[:MAX_BG_TILES]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dir", default="data/cache/codebrim_raw/original_dataset", help="folder with images/ and annotations/"
    )
    ap.add_argument("--out", default="data/cache/codebrim_patches.npz")
    a = ap.parse_args()
    t0 = time.monotonic()
    X, Y, S, I = [], [], [], []
    root = Path(a.dir)
    ann = sorted((root / "annotations").glob("image_*.xml"))
    skipped = 0
    for i, an in enumerate(ann):
        m = re.fullmatch(r"image_(\d+)\.xml", an.name)
        iid = int(m.group(1))
        jp = root / "images" / f"image_{iid:07d}.jpg"
        boxes = parse_boxes(an.read_bytes()) if jp.is_file() else []
        if not boxes:
            skipped += 1
            continue
        try:
            img = Image.open(jp)
            w0, h0 = img.size
            img.draft("RGB", (w0 // 2, h0 // 2))
            img.load()
        except (OSError, ValueError):
            skipped += 1
            continue
        rng = np.random.default_rng(iid)
        for patch, lab in tiles_for(img, boxes, rng, w0, h0):
            X.append(patch)
            Y.append(lab)
            S.append(split_of(iid))
            I.append(iid)
        if i % 100 == 0:
            print(f"{i}/{len(ann)} images, {len(X)} patches, {time.monotonic() - t0:.0f}s", flush=True)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, X=np.stack(X), Y=np.stack(Y), split=np.array(S, np.int8), image_id=np.array(I, np.int32))
    S = np.array(S)
    print(
        f"wrote {a.out}: {len(X)} patches from {len(set(I))} images ({skipped} skipped); per split {[int((S == k).sum()) for k in range(3)]}"
    )


if __name__ == "__main__":
    main()
