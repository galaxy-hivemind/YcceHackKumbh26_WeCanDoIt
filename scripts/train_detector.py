#!/usr/bin/env python3
"""Train the ITERATION_002 knock detector (NumPy logistic regression) and choose its threshold.

Data: synthetic geometry + ESC-50 audio. Train = folds 1-3, threshold tuning = fold 4. Fold 5 (test) is NEVER
touched here (scripts/eval_detection.py uses it). Writes models/knock_detector_v1.npz (git-ignored).

    uv run python scripts/build_clip_bank.py && uv run python scripts/train_detector.py
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from subsurface.detection.analyze import extract  # noqa: E402
from subsurface.detection.cache import load_cases, save_cases  # noqa: E402
from subsurface.detection.dataset import make_case  # noqa: E402
from subsurface.detection.detector import MODEL_PATH, fit_logreg  # noqa: E402
from subsurface.detection.features import character_features  # noqa: E402

MIX = [
    "knock_synth",
    "knock_synth",
    "knock_real",
    "knock_real",
    "noise_only",
    "decoy_generator",
    "decoy_generator",
    "decoy_clutter",
    "decoy_clutter",
    "decoy_clutter",
]


def one(args):
    kind, seed, split = args
    c = make_case(kind, seed, split)
    ex = extract(c.rec)
    return (
        c.label,
        kind,
        ex.localization.status,
        None if ex.beam is None else ex.beam.astype(np.float32),
        c.truth.get("snr_db"),
        c.truth.get("class"),
        ex.extras.get("coherence_fraction"),
    )


def build(split: str, n: int, workers: int):
    jobs = [(MIX[i % len(MIX)], i, split) for i in range(n)]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(one, jobs, chunksize=8))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-train", type=int, default=1200)
    ap.add_argument("--n-tune", type=int, default=600)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--l2", type=float, default=10.0)
    ap.add_argument("--cache-only", action="store_true")
    ap.add_argument("--cache", default=str(ROOT / "data/cache/beams_iter002.npz"))
    ap.add_argument("--model-out", default=str(MODEL_PATH))
    ap.add_argument(
        "--reuse-cache",
        action="store_true",
        help="reuse the beam cache (refused if n-train/n-tune or the code changed)",
    )
    a = ap.parse_args()
    # Cache of our own extracted beams: plain arrays (no pickle), keyed to sizes and code version (SEC-021).
    cache = Path(a.cache)
    t0 = time.time()
    if a.reuse_cache and cache.is_file():
        tr, tu = load_cases(cache, a.n_train, a.n_tune)
    else:
        tr, tu = build("train", a.n_train, a.workers), build("tune", a.n_tune, a.workers)
        save_cases(cache, tr, tu)
    print(f"cases ready in {time.time() - t0:.0f} s")
    if a.cache_only:
        return 0
    fs, band = 4000.0, (40.0, 800.0)
    ftr = [None if r[3] is None else character_features(r[3].astype(float), fs, band) for r in tr]
    ftu = [None if r[3] is None else character_features(r[3].astype(float), fs, band) for r in tu]
    Xtr = np.array([f for f in ftr if f is not None])
    ytr = np.array([r[0] for r, f in zip(tr, ftr, strict=True) if f is not None], float)
    print(
        f"train: {len(tr)} cases, {len(ytr)} reached the classifier ({int(ytr.sum())} knock, {int((1 - ytr).sum())} clutter)"
    )
    det = fit_logreg(Xtr, ytr, l2=a.l2)
    sc_tu = [None if f is None else float(det.score(f)[0]) for f in ftu]
    c_tu = [r[6] for r in tu]
    n_dec = sum(r[0] == 0 for r in tu)
    n_pos = sum(r[0] == 1 for r in tu)
    neg_all = np.sort([s for r, s in zip(tu, sc_tu, strict=True) if r[0] == 0 and s is not None])[::-1]
    det.threshold = float(min(0.99, neg_all[0] + 0.01))
    det.threshold_sensitive = float(min(det.threshold, neg_all[int(0.02 * n_dec)] + 0.01))
    edges = np.array([0.3, 0.5])
    bin_of = lambda c: int(np.searchsorted(edges, c, side="right"))  # noqa: E731
    bs, bv, br = [], [], []
    for k in range(len(edges) + 1):
        nk = np.sort(
            [s for r, s, c in zip(tu, sc_tu, c_tu, strict=True) if r[0] == 0 and s is not None and bin_of(c) == k]
        )[::-1]
        if len(nk) < 10:
            bs.append(det.threshold)
            bv.append(det.threshold_sensitive)
            br.append(det.threshold_sensitive * 0.5)
            continue
        bs.append(float(min(0.99, nk[0] + 0.01)))
        bv.append(float(min(bs[-1], nk[int(0.02 * len(nk))] + 0.01)))
        pk = [s for r, s, c in zip(tu, sc_tu, c_tu, strict=True) if r[0] == 1 and s is not None and bin_of(c) == k]
        br.append(float(min(bv[-1], max(0.01, np.quantile(pk, 0.05)))) if pk else bv[-1] * 0.5)
        print(
            f"  bin c in {'<' + str(edges[0]) if k == 0 else ('>=' + str(edges[-1]) if k == len(edges) else str(edges[k - 1]) + '-' + str(edges[k]))}: "
            f"{len(nk)} decoys reached, strict thr {bs[-1]:.3f}, sensitive thr {bv[-1]:.3f}"
        )
    det.bin_edges, det.bin_strict, det.bin_sensitive, det.bin_recall = edges, np.array(bs), np.array(bv), np.array(br)
    for mode in ("strict", "sensitive", "recall"):
        rec_ = sum(
            1
            for r, s, c in zip(tu, sc_tu, c_tu, strict=True)
            if r[0] == 1 and s is not None and s >= det.threshold_for(mode, c)
        )
        fa = sum(
            1
            for r, s, c in zip(tu, sc_tu, c_tu, strict=True)
            if r[0] == 0 and s is not None and s >= det.threshold_for(mode, c)
        )
        print(f"{mode:9s}: tune recall {rec_}/{n_pos} = {rec_ / n_pos:.3f}; decoy false alarms {fa}/{n_dec}")
    det.meta.update({"n_tune_decoys": int(n_dec), "trained": time.strftime("%Y-%m-%d"), "l2": a.l2})
    det.save(Path(a.model_out))
    print(f"saved {a.model_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
