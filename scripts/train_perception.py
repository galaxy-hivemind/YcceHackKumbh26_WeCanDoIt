#!/usr/bin/env python3
"""Train the perception CNN (ITERATION_010) and write models/perception_v1.npz and docs/quality/eval_perception.json.

Needs torch (training only; NOT a runtime dependency: inference is NumPy). Data: our own simulated patches
(always) and, if present, CODEBRIM patches extracted by scripts/extract_codebrim.py (non-commercial licence, never
committed). Splits are fixed in advance: synthetic by seed range, CODEBRIM by source-image id. The test split is
used once, for the final report. Temperatures are fitted on the tuning split only.

Usage: uv run python scripts/train_perception.py [--epochs 14] [--n-train 9000] [--real data/cache/codebrim_patches.npz]
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from subsurface.perception import calibration as C
from subsurface.perception import model as M
from subsurface.perception import quality, render

SEEDS = {"train": 1000, "tune": 2000, "test": 3000}
KINDS = ("clean", "blur", "dust", "dark")


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        ch = (3, *M.CHANNELS)
        self.convs = nn.ModuleList([nn.Conv2d(ch[i], ch[i + 1], 3, padding=1) for i in range(3)])
        self.defects = nn.Linear(ch[-1], len(M.DEFECTS))
        self.material = nn.Linear(ch[-1], len(M.MATERIALS))

    def forward(self, x):
        for c in self.convs:
            x = torch.nn.functional.max_pool2d(torch.relu(c(x)), 2)
        g = x.mean(dim=(2, 3))
        return self.defects(g), self.material(g)

    def arrays(self):
        a = {}
        for k, c in zip(("c1", "c2", "c3"), self.convs, strict=True):
            a[k + "w"], a[k + "b"] = c.weight.detach().numpy(), c.bias.detach().numpy()
        a["dw"], a["db"] = self.defects.weight.detach().numpy(), self.defects.bias.detach().numpy()
        a["mw"], a["mb"] = self.material.weight.detach().numpy(), self.material.bias.detach().numpy()
        return a


def synth(split: str, n: int, mix: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    xs, ys, ms, ks = [], [], [], []
    per = {"clean": 0.7, "blur": 0.1, "dust": 0.1, "dark": 0.1} if mix else {"clean": 1.0}
    for i, (kind, share) in enumerate(per.items()):
        m = int(round(n * share))
        x, y, mat = render.make_set(m, SEEDS[split] + 17 * i, kind)
        xs.append(x)
        ys.append(y)
        ms.append(mat)
        ks += [kind] * m
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(ms), np.array(ks)


def to_t(x):
    return torch.from_numpy(M.preprocess(x))


def logits_np(net, x, bs=1024):
    net.eval()
    od, om = [], []
    with torch.no_grad():
        for i in range(0, len(x), bs):
            d, m = net(to_t(x[i : i + bs]))
            od.append(d.numpy()), om.append(m.numpy())
    return np.concatenate(od), np.concatenate(om)


def defect_report(ld, y, t):
    p = 1 / (1 + np.exp(-np.clip(ld / t, -40, 40)))
    rep = {}
    for j, name in enumerate(M.DEFECTS):
        pred, yy = p[:, j] >= 0.5, y[:, j] >= 0.5
        tp, fp, fn, tn = (
            int((pred & yy).sum()),
            int((pred & ~yy).sum()),
            int((~pred & yy).sum()),
            int((~pred & ~yy).sum()),
        )
        rep[name] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "n": len(yy),
            "accuracy": (tp + tn) / len(yy),
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "accuracy_ci95": [round(v, 4) for v in C.wilson(tp + tn, len(yy))],
        }
    conf, ok = C.binary_confidence(p, y)
    return rep, C.ece(conf, ok)


def material_report(lm, mat, t):
    z = lm / t
    z = z - z.max(axis=1, keepdims=True)
    p = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    ok = p.argmax(1) == mat
    return {
        "accuracy": float(ok.mean()),
        "n": len(mat),
        "accuracy_ci95": [round(v, 4) for v in C.wilson(int(ok.sum()), len(mat))],
    }, C.ece(p.max(1), ok)


def gate_eval(n_images: int = 150, patches_per_image: int = 16) -> dict:
    out = {}
    for i, kind in enumerate(KINDS):
        x, _, _ = render.make_set(n_images * patches_per_image, 9000 + 31 * i, kind)
        ok = sum(
            quality.check(x[j * patches_per_image : (j + 1) * patches_per_image])["usable"] for j in range(n_images)
        )
        out[kind] = {"usable": ok, "n_images": n_images, "usable_rate": ok / n_images}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=14)
    ap.add_argument("--n-train", type=int, default=9000)
    ap.add_argument("--n-eval", type=int, default=2000)
    ap.add_argument("--real", default="")
    ap.add_argument("--out", default=str(M.MODEL_PATH))
    ap.add_argument("--report", default="docs/quality/eval_perception.json")
    a = ap.parse_args()
    torch.manual_seed(0), np.random.seed(0)
    t0 = time.monotonic()
    Xtr, Ytr, Mtr, _ = synth("train", a.n_train, mix=True)
    Mmask_tr = np.ones(len(Xtr), np.float32)
    real = None
    if a.real and Path(a.real).is_file():
        z = np.load(a.real, allow_pickle=False)
        real = {k: z[k] for k in z.files}
        tr = real["split"] == 0
        Xtr = np.concatenate([Xtr, real["X"][tr]])
        Ytr = np.concatenate([Ytr, real["Y"][tr]])
        Mtr = np.concatenate([Mtr, np.zeros(int(tr.sum()), np.int64)])
        Mmask_tr = np.concatenate(
            [Mmask_tr, np.zeros(int(tr.sum()), np.float32)]
        )  # real patches carry no material label
    net = Net()
    opt = torch.optim.Adam(net.parameters(), lr=2e-3, weight_decay=1e-5)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
    rng = np.random.default_rng(0)
    xt, yt, mt, mk = to_t(Xtr), torch.from_numpy(Ytr), torch.from_numpy(Mtr), torch.from_numpy(Mmask_tr)
    for ep in range(a.epochs):
        net.train()
        perm = rng.permutation(len(xt))
        tot = 0.0
        for i in range(0, len(perm), 128):
            idx = torch.from_numpy(perm[i : i + 128])
            xb = xt[idx]
            if rng.random() < 0.5:
                xb = torch.flip(xb, dims=(3,))  # mirror images are as plausible as the originals
            if rng.random() < 0.5:
                xb = torch.flip(xb, dims=(2,))
            ld, lm = net(xb)
            loss = nn.functional.binary_cross_entropy_with_logits(ld, yt[idx])
            ce = nn.functional.cross_entropy(lm, mt[idx], reduction="none")
            loss = loss + (ce * mk[idx]).sum() / mk[idx].sum().clamp(min=1)
            opt.zero_grad(), loss.backward(), opt.step()
            tot += float(loss.detach()) * len(idx)
        sched.step()
        print(f"epoch {ep + 1}/{a.epochs} loss {tot / len(perm):.4f}", flush=True)

    # ---- calibration on the tuning split only ----
    Xtu, Ytu, Mtu, _ = synth("tune", a.n_eval, mix=True)
    ldt, lmt = logits_np(net, Xtu)
    Ycal, ldcal = Ytu, ldt
    if real is not None:
        tu = real["split"] == 1
        ldr, _ = logits_np(net, real["X"][tu])
        Ycal, ldcal = np.concatenate([Ytu, real["Y"][tu]]), np.concatenate([ldt, ldr])
    t_def = C.fit_temperature(lambda t: C.bce(ldcal, Ycal, t))
    t_mat = C.fit_temperature(lambda t: C.nll(lmt, Mtu, t))
    digest = M.save(Path(a.out), net.arrays(), {"temperature_defects": t_def, "temperature_material": t_mat})

    rep = {
        "environment": {"python": platform.python_version(), "torch": torch.__version__, "machine": platform.machine()},
        "data": "synthetic patches from our own renderer"
        + (" + CODEBRIM patches (defects only)" if real is not None else ""),
        "model_sha256": digest,
        "temperatures": {"defects": t_def, "material": t_mat},
        "epochs": a.epochs,
        "n_train": int(len(Xtr)),
        "splits": {"synthetic_seed_base": SEEDS},
        "tune": {},
        "test": {},
    }
    rep["tune"]["defects_ece_before"] = C.ece(*C.binary_confidence(1 / (1 + np.exp(-ldcal)), Ycal))
    rep["tune"]["defects_ece_after"] = C.ece(*C.binary_confidence(1 / (1 + np.exp(-ldcal / t_def)), Ycal))
    rep["tune"]["defects_calibration_set"] = (
        "synthetic tune + CODEBRIM tune patches" if real is not None else "synthetic tune"
    )
    rep["tune"]["material_ece_before"] = material_report(lmt, Mtu, 1.0)[1]
    rep["tune"]["material_ece_after"] = material_report(lmt, Mtu, t_mat)[1]

    # ---- final test (used once) ----
    rep["test"]["synthetic"] = {}
    for kind in KINDS:
        x, y, m = render.make_set(a.n_eval, SEEDS["test"] + 100 + KINDS.index(kind), kind)
        ld, lm = logits_np(net, x)
        d_rep, d_ece = defect_report(ld, y, t_def)
        _, d_ece_raw = defect_report(ld, y, 1.0)
        m_rep, m_ece = material_report(lm, m, t_mat)
        rep["test"]["synthetic"][kind] = {
            "defects": d_rep,
            "defects_ece": d_ece,
            "defects_ece_uncalibrated": d_ece_raw,
            "material": m_rep,
            "material_ece": m_ece,
        }
    if real is not None:
        te = real["split"] == 2
        rep["test"]["codebrim"] = {}
        rng_d = np.random.default_rng(5)
        n_img = int(len(np.unique(real["image_id"][te])))
        for kind in KINDS:
            xs = real["X"][te]
            if kind != "clean":
                xs = np.stack([render.degrade(q.astype(np.float32), kind, rng_d) for q in xs]).astype(np.uint8)
            ld, _ = logits_np(net, xs)
            d_rep, d_ece = defect_report(ld, real["Y"][te], t_def)
            _, d_ece_raw = defect_report(ld, real["Y"][te], 1.0)
            rep["test"]["codebrim"][kind] = {
                "defects": d_rep,
                "defects_ece": d_ece,
                "defects_ece_uncalibrated": d_ece_raw,
                "n_patches": int(te.sum()),
                "n_source_images": n_img,
            }
        # presence precision at several confidence thresholds, and the material head on real concrete photos
        ld, _ = logits_np(net, real["X"][te])
        p_real = 1 / (1 + np.exp(-np.clip(ld / t_def, -40, 40)))
        rep["test"]["codebrim_presence_by_threshold"] = {
            name: {
                f"{thr:.1f}": {
                    "predicted": int((p_real[:, j] >= thr).sum()),
                    "correct": int(((p_real[:, j] >= thr) & (real["Y"][te][:, j] >= 0.5)).sum()),
                }
                for thr in (0.5, 0.6, 0.7, 0.8, 0.9)
            }
            for j, name in enumerate(M.DEFECTS)
        }
        _, lm_real = logits_np(net, real["X"][te])
        zm = lm_real / t_mat
        zm = zm - zm.max(axis=1, keepdims=True)
        pm = np.exp(zm) / np.exp(zm).sum(axis=1, keepdims=True)
        rep["test"]["codebrim_material_head"] = {
            "note": "CODEBRIM shows concrete bridges, so the expected answer is concrete (some are reinforced concrete)",
            "share_predicted": {m: float((pm.argmax(1) == i).mean()) for i, m in enumerate(M.MATERIALS)},
            "mean_top_confidence": float(pm.max(1).mean()),
            "n_patches": int(len(pm)),
        }
        # the gate on real photos: the tiles of one source image, clean and degraded
        g_real = {}
        ids = np.unique(real["image_id"][te])
        for kind in KINDS:
            ok = 0
            for iid in ids:
                xs = real["X"][te][real["image_id"][te] == iid]
                if kind != "clean":
                    xs = np.stack([render.degrade(q.astype(np.float32), kind, rng_d) for q in xs]).astype(np.uint8)
                ok += quality.check(xs)["usable"]
            g_real[kind] = {"usable": int(ok), "n_images": int(len(ids)), "usable_rate": ok / len(ids)}
        rep["quality_gate_codebrim_test"] = g_real
        rep["codebrim_splits_by_image"] = {
            n: int(len(np.unique(real["image_id"][real["split"] == i])))
            for i, n in enumerate(("train", "tune", "test"))
        }
    rep["quality_gate"] = {"gate": quality.GATE, "by_degradation": gate_eval()}
    rep["wall_time_s"] = round(time.monotonic() - t0, 1)
    Path(a.report).write_text(json.dumps(rep, indent=1))
    print("model", digest[:12], f"T_def {t_def:.2f} T_mat {t_mat:.2f}", "->", a.report)


if __name__ == "__main__":
    main()
