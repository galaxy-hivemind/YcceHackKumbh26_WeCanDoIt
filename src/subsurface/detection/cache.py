"""Safe cache for extracted beams (replaces pickle, SEC-021): plain arrays, ``allow_pickle=False``, keyed to the
requested sizes and to a fingerprint of the code that produced the beams, so a stale or foreign cache is refused."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

PKG = Path(__file__).resolve().parents[1]
BANK_FILE = PKG.parents[1] / "data" / "cache" / "esc50_4k.npz"
FIELDS = ("label", "kind", "status", "snr", "cls", "coh")


def code_fingerprint() -> str:
    h = hashlib.sha256()
    for sub in ("detection", "localization", "signal"):
        for f in sorted((PKG / sub).glob("*.py")):
            h.update(f.name.encode())
            h.update(f.read_bytes())
    if BANK_FILE.is_file():  # a rebuilt bank must invalidate old beams
        with BANK_FILE.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    h.update(f"numpy={np.__version__}".encode())
    return h.hexdigest()


def _pack(rows: list[tuple], prefix: str) -> dict:
    n_beam = next((len(r[3]) for r in rows if r[3] is not None), 0)
    beams = np.full((len(rows), n_beam), np.nan, dtype=np.float32)
    for i, r in enumerate(rows):
        if r[3] is not None:
            beams[i] = r[3]
    return {
        f"{prefix}_beams": beams,
        f"{prefix}_label": np.array([r[0] for r in rows], dtype=np.int64),
        f"{prefix}_kind": np.array([r[1] for r in rows]),
        f"{prefix}_status": np.array([r[2] for r in rows]),
        f"{prefix}_snr": np.array([np.nan if r[4] is None else r[4] for r in rows], dtype=np.float64),
        f"{prefix}_cls": np.array(["" if r[5] is None else r[5] for r in rows]),
        f"{prefix}_coh": np.array([np.nan if r[6] is None else r[6] for r in rows], dtype=np.float64),
    }


def _unpack(z, prefix: str) -> list[tuple]:
    beams = z[f"{prefix}_beams"]
    out = []
    for i in range(len(beams)):
        b = beams[i]
        none = bool(np.isnan(b).any()) if b.size else True
        snr, coh = float(z[f"{prefix}_snr"][i]), float(z[f"{prefix}_coh"][i])
        out.append(
            (
                int(z[f"{prefix}_label"][i]),
                str(z[f"{prefix}_kind"][i]),
                str(z[f"{prefix}_status"][i]),
                None if none else b,
                None if np.isnan(snr) else snr,
                str(z[f"{prefix}_cls"][i]) or None,
                None if np.isnan(coh) else coh,
            )
        )
    return out


def save_cases(path: Path, train: list[tuple], tune: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        header=np.array([len(train), len(tune)], dtype=np.int64),
        fingerprint=np.array(code_fingerprint()),
        **_pack(train, "train"),
        **_pack(tune, "tune"),
    )


def load_cases(path: Path, n_train: int, n_tune: int) -> tuple[list[tuple], list[tuple]]:
    """Raise ValueError if the cache was built for other sizes or by other code."""
    z = np.load(path, allow_pickle=False)
    if [int(v) for v in z["header"]] != [n_train, n_tune]:
        raise ValueError("cache was built for different n-train/n-tune; rebuild without --reuse-cache")
    if str(z["fingerprint"]) != code_fingerprint():
        raise ValueError("cache was built by different code; rebuild without --reuse-cache")
    return _unpack(z, "train"), _unpack(z, "tune")
