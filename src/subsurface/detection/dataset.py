"""Training / evaluation case generator for ITERATION_002 (synthetic geometry + ESC-50 audio).

Every case is a multi-channel recording with exact ground truth and a label:
  label 1 (knock):  a buried knock source (synthetic taps or real ESC-50 knock-like clips), optionally with a
                    coherent background source (generator comb or ESC-50 clutter) and sensor noise;
  label 0 (decoy):  noise only, a coherent generator comb at a random place, or an ESC-50 clutter clip as a
                    coherent point source (plus sensor noise). No knock present.
SNR = in-band power of the knock (or decoy) over in-band power of everything else, per channel.
ESC-50 folds: train 1-3, tune 4, test 5 (never mixed). Airborne single-channel audio propagated through the
synthetic geometry: NOT real through-rubble data.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import errors as E
from ..localization.synth import _bandlimited_noise, _tap_envelope, default_sensors
from ..localization.types import Recording, Sensor
from ..signal.filters import band_power

FS = 4000.0
DURATION = 4.0
BAND = (40.0, 800.0)
SPLIT_FOLDS = {"train": (1, 2, 3), "tune": (4,), "test": (5,)}
SPLIT_SEED = {"train": 0, "tune": 1_000_000, "test": 2_000_000}
KINDS = ("knock_synth", "knock_real", "noise_only", "decoy_generator", "decoy_clutter")
BANK_PATH = Path(__file__).resolve().parents[3] / "data" / "cache" / "esc50_4k.npz"
_bank: dict | None = None


def bank_available() -> bool:
    return BANK_PATH.is_file()


MAX_BANK_BYTES = 256 * 1024 * 1024


def load_bank() -> dict:
    """Load and validate the clip bank (SEC-023): size cap, shapes, and every (role, fold) must be non-empty."""
    global _bank
    if _bank is None:
        if not BANK_PATH.is_file():
            raise E.InputValidationError(
                "ESC-50 clip bank missing: run scripts/build_clip_bank.py", code=E.BANK_MISSING
            )
        try:
            if BANK_PATH.stat().st_size > MAX_BANK_BYTES:
                raise E.InputValidationError("clip bank too large", code=E.FILE_TOO_LARGE)
            z = np.load(BANK_PATH, allow_pickle=False)
            bank = {k: z[k] for k in ("clips", "category", "fold", "role")}
        except E.SubSurfaceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise E.InputValidationError("could not read the ESC-50 clip bank", code=E.BAD_FILE_FORMAT) from exc
        n = len(bank["clips"])
        if (
            bank["clips"].ndim != 2
            or bank["clips"].shape[1] < 16000 + 400
            or not all(len(bank[k]) == n for k in ("category", "fold", "role"))
        ):
            raise E.InputValidationError("clip bank has inconsistent shapes", code=E.BAD_FILE_FORMAT)
        for role in ("knock", "clutter"):
            for fold in (1, 2, 3, 4, 5):
                if not np.any((bank["role"] == role) & (bank["fold"] == fold)):
                    raise E.InputValidationError(
                        f"clip bank has no {role} clips for fold {fold}", code=E.BAD_FILE_FORMAT
                    )
        _bank = bank
    return _bank


@dataclass
class Case:
    rec: Recording
    label: int
    kind: str
    truth: dict


def _clip(rng: np.random.Generator, role: str, folds: tuple[int, ...], n_tot: int) -> tuple[np.ndarray, str]:
    bk = load_bank()
    ok = np.where((bk["role"] == role) & np.isin(bk["fold"], folds))[0]
    i = int(rng.choice(ok))
    x = bk["clips"][i].astype(float)
    step = 1000
    starts = np.arange(0, len(x) - n_tot + 1, step)
    en = np.array([np.sum(x[s : s + n_tot] ** 2) for s in starts])
    good = starts[en >= 0.5 * en.max()] if en.max() > 0 else starts
    s = int(rng.choice(good))
    return x[s : s + n_tot], str(bk["category"][i])


def _generator_wave(rng: np.random.Generator, n_tot: int, fs: float) -> np.ndarray:
    f0 = float(rng.uniform(30, 120))
    t = np.arange(n_tot) / fs
    w = sum(
        (1.0 / h) * np.cos(2 * np.pi * f0 * h * t + rng.uniform(0, 2 * np.pi))
        for h in range(1, int(0.95 * fs / 2 / f0))
    )
    return w + float(rng.uniform(0.1, 0.6)) * _bandlimited_noise(rng, n_tot, fs, (40, 800))


def _propagate(wave: np.ndarray, pos: np.ndarray, src: np.ndarray, v: float, fs: float, n: int, pad: int) -> np.ndarray:
    d = np.linalg.norm(pos - src, axis=1)
    spec = np.fft.rfft(wave)
    f = np.fft.rfftfreq(len(wave), 1 / fs)
    out = np.empty((len(pos), n))
    for k in range(len(pos)):
        sh = np.fft.irfft(spec * np.exp(-2j * np.pi * f * d[k] / v), len(wave))
        out[k] = sh[pad : pad + n] / max(d[k], 1.0)
    return out


def _sensor_noise(rng: np.random.Generator, n_ch: int, n: int, fs: float, kind: str) -> np.ndarray:
    out = np.empty((n_ch, n))
    nf = np.fft.rfftfreq(n, 1 / fs)
    for k in range(n_ch):
        w = rng.standard_normal(n)
        if kind == "flood":
            sp = np.fft.rfft(w)
            sp[1:] /= np.sqrt(np.maximum(nf[1:], 1.0) / 50.0)
            w = np.fft.irfft(sp, n)
        out[k] = w
    return out


def _compose(clean, noise, bg, rho_db, snr_db):
    p_n = band_power(noise, FS, *BAND)
    nuis = noise
    if bg is not None:
        p_b = band_power(bg, FS, *BAND)
        nuis = noise + bg * np.sqrt(p_n / p_b * 10 ** (rho_db / 10.0))[:, None]
    p_nu = band_power(nuis, FS, *BAND)
    p_s = band_power(clean, FS, *BAND)
    return clean + nuis * np.sqrt(p_s / (p_nu * 10 ** (snr_db / 10.0)))[:, None]


def make_case(
    kind: str,
    seed: int,
    split: str,
    snr_db: float | None = None,
    velocity: float | None = None,
    background: bool | None = None,
    noise_kind: str | None = None,
) -> Case:
    """Deterministic case for (kind, seed, split). ``snr_db`` fixes the SNR; ``background`` forces/forbids a coherent
    nuisance source for knock cases (None = random 50%); ``noise_kind`` fixes the sensor-noise colour."""
    assert kind in KINDS and split in SPLIT_FOLDS
    rng = np.random.default_rng([SPLIT_SEED[split] + seed, KINDS.index(kind)])
    folds = SPLIT_FOLDS[split]
    sensors = default_sensors()
    pos = np.array([s.position_m for s in sensors])
    v = float(velocity if velocity is not None else rng.uniform(2700, 3300))
    n = int(DURATION * FS)
    pad = int(np.ceil(60.0 / v * FS)) + 64
    n_tot = n + 2 * pad
    drawn = str(rng.choice(["white", "flood"]))
    noise_kind = noise_kind or drawn
    noise = _sensor_noise(rng, len(sensors), n, FS, noise_kind)
    label = 1 if kind.startswith("knock") else 0
    truth: dict = {"kind": kind, "label": label, "velocity_m_s": v, "noise": noise_kind}
    src = None
    if kind == "noise_only":
        data = noise / np.sqrt(band_power(noise, FS, *BAND))[:, None]
        truth["source_m"] = None
        truth["snr_db"] = None
    else:
        if label:
            src = np.array([rng.uniform(-8, 8), rng.uniform(-8, 8), -rng.uniform(2, 8)])
            snr = float(snr_db if snr_db is not None else rng.uniform(-12, 5))
            if kind == "knock_synth":
                wave = _bandlimited_noise(rng, n_tot, FS, (60, 600)) * _tap_envelope(
                    rng, n_tot, FS, float(rng.uniform(2, 8))
                )
                truth["class"] = "synthetic_taps"
            else:
                wave, cls = _clip(rng, "knock", folds, n_tot)
                truth["class"] = cls
        else:
            snr = float(snr_db if snr_db is not None else rng.uniform(-12, 5))
            if kind == "decoy_generator":
                src = np.array([rng.uniform(-10, 10), rng.uniform(-10, 10), rng.uniform(-1.5, 0.5)])
                wave = _generator_wave(rng, n_tot, FS)
                truth["class"] = "generator_comb"
            else:
                src = np.array([rng.uniform(-10, 10), rng.uniform(-10, 10), rng.uniform(-8, 0.5)])
                wave, cls = _clip(rng, "clutter", folds, n_tot)
                truth["class"] = cls
        clean = _propagate(wave, pos, src, v, FS, n, pad)
        bg, rho = None, 0.0
        want_bg = rng.random() < 0.5 if background is None else background
        if label and want_bg:  # a coherent nuisance source somewhere else
            bsrc = np.array([rng.uniform(-10, 10), rng.uniform(-10, 10), rng.uniform(-6, 0.5)])
            bw = _generator_wave(rng, n_tot, FS) if rng.random() < 0.5 else _clip(rng, "clutter", folds, n_tot)[0]
            bg, rho = _propagate(bw, pos, bsrc, v, FS, n, pad), float(rng.uniform(-5, 8))
            truth["background"] = True
        data = _compose(clean, noise, bg, rho, snr)
        truth["source_m"] = [float(a) for a in src]
        truth["snr_db"] = snr
    rec = Recording(
        fs_hz=FS,
        sensors=[Sensor(s.id, s.position_m, s.type) for s in sensors],
        data=data,
        meta={"synthetic": True, "kind": kind, "seed": seed, "split": split},
    )
    return Case(rec, label, kind, truth)
