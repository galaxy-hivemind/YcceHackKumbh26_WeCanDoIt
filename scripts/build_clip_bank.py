#!/usr/bin/env python3
"""Build the 4 kHz ESC-50 clip bank used by the ITERATION_002 dataset builder.

ESC-50 is CC BY-NC: the bank lives in git-ignored data/cache/. Run once (offline):
    uv run python scripts/build_clip_bank.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parents[1]
KNOCK = ["door_wood_knock", "mouse_click", "keyboard_typing", "footsteps"]
CLUTTER = [
    "engine",
    "vacuum_cleaner",
    "washing_machine",
    "chainsaw",
    "hand_saw",
    "pouring_water",
    "rain",
    "water_drops",
    "wind",
    "sea_waves",
    "crickets",
    "helicopter",
    "airplane",
    "train",
    "crackling_fire",
    "thunderstorm",
]


def main() -> int:
    base = next((ROOT / "data/raw/esc50/x").glob("*/"), None)
    if base is None:
        print("ESC-50 not found under data/raw/esc50/x")
        return 1
    rows = list(csv.DictReader(open(base / "meta/esc50.csv")))
    want = {c: ("knock" if c in KNOCK else "clutter") for c in KNOCK + CLUTTER}
    clips, cats, folds, roles = [], [], [], []
    for r in rows:
        if r["category"] not in want:
            continue
        fs, x = wavfile.read(base / "audio" / r["filename"])
        y = resample_poly(x.astype(np.float64) / 32768.0, 40, 441)  # 44.1 kHz -> 4 kHz
        clips.append(y.astype(np.float32))
        cats.append(r["category"])
        folds.append(int(r["fold"]))
        roles.append(want[r["category"]])
    n = min(len(c) for c in clips)
    out = ROOT / "data/cache/esc50_4k.npz"
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        out,
        clips=np.stack([c[:n] for c in clips]),
        category=np.array(cats),
        fold=np.array(folds),
        role=np.array(roles),
        fs=np.float64(4000.0),
    )
    print(
        f"wrote {out}: {len(clips)} clips x {n} samples; knock={roles.count('knock')} clutter={roles.count('clutter')}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
