"""Synthetic multi-channel recording generator with exact ground truth (FR-EVAL / PRD 15.8).

Forward model (documented limitations):
  * point source, homogeneous velocity ``v`` (straight rays) -> arrival time |r - s_i| / v;
  * 1/r geometric spreading; no attenuation, no reflections, no mode conversion;
  * the source is a band-limited random "tapping/scratching" emission (PRD Q2 is open, so this
    is an assumption, not a claim about real survivors);
  * delays are applied by an exact frequency-domain phase shift, so fractional delays are exact;
  * noise is independent per channel (a coherent generator source is ITERATION_002).

SNR definition (PROPOSED, recorded in docs): in each channel, the mean-square power of the clean
signal inside the analysis band divided by the mean-square power of the noise inside the same band,
over the whole record, in dB. Every channel gets the same SNR.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import errors as E
from ..signal.filters import band_power, check_band
from .types import Recording, Sensor, validate_recording

NOISE_TYPES = ("white", "flood", "generator")


@dataclass
class SynthConfig:
    source_m: tuple[float, float, float] = (3.0, -2.0, -5.0)
    velocity_m_s: float = 3000.0
    fs_hz: float = 4000.0
    duration_s: float = 4.0
    snr_db: float = -5.0
    noise_type: str = "white"
    seed: int = 0
    band_hz: tuple[float, float] = (40.0, 800.0)
    source_band_hz: tuple[float, float] = (60.0, 600.0)
    tap_rate_hz: float = 6.0
    sensors: list[Sensor] | None = None
    generator_fundamental_hz: float = 50.0
    noise_only: bool = False  # empty-rubble recording: noise (unit std) and no source at all


def default_sensors() -> list[Sensor]:
    """8 sensors: surface ring, elevated rubble-pile points and one shallow borehole.

    Not coplanar, so depth is observable (assumption A5)."""
    pts = [
        (-10.0, -8.0, 0.0),
        (10.0, -8.0, 0.5),
        (12.0, 7.0, 0.0),
        (-9.0, 9.0, 1.0),
        (0.0, -11.0, 2.5),
        (1.0, 11.0, 2.0),
        (-12.0, 0.5, 3.0),
        (6.0, 0.0, -1.5),
    ]
    return [Sensor(id=f"S{i + 1}", position_m=p, type="geophone") for i, p in enumerate(pts)]


def _bandlimited_noise(rng: np.random.Generator, n: int, fs: float, band: tuple[float, float]) -> np.ndarray:
    spec = rng.standard_normal(n // 2 + 1) + 1j * rng.standard_normal(n // 2 + 1)
    f = np.fft.rfftfreq(n, 1 / fs)
    spec[(f < band[0]) | (f > band[1])] = 0
    return np.fft.irfft(spec, n)


def _tap_envelope(rng: np.random.Generator, n: int, fs: float, rate: float) -> np.ndarray:
    """Positive intermittent envelope: Poisson-ish bursts (taps) with exponential decay."""
    env = np.zeros(n)
    n_taps = max(1, int(rate * n / fs))
    for t0 in rng.integers(0, n, size=n_taps):
        length = int(0.08 * fs)
        k = np.arange(min(length, n - t0))
        env[t0 : t0 + len(k)] += np.exp(-k / (0.02 * fs))
    return 0.15 + env  # small floor: scratching between taps


def generate(cfg: SynthConfig) -> tuple[Recording, dict]:
    """Return (recording, ground_truth). Deterministic for a given config."""
    if cfg.noise_type not in NOISE_TYPES:
        raise E.InputValidationError(f"noise_type must be one of {NOISE_TYPES}", code=E.BAD_PARAMETER)
    check_band(cfg.fs_hz, *cfg.band_hz)
    if not (cfg.velocity_m_s > 0 and cfg.duration_s > 0.1 and cfg.fs_hz > 0):
        raise E.InputValidationError("velocity, duration and fs must be positive", code=E.BAD_PARAMETER)
    sensors = cfg.sensors or default_sensors()
    pos = np.array([s.position_m for s in sensors], float)
    src = np.asarray(cfg.source_m, float)
    rng = np.random.default_rng(cfg.seed)
    fs = cfg.fs_hz
    n = int(round(cfg.duration_s * fs))
    dists = np.linalg.norm(pos - src, axis=1)
    taus = dists / cfg.velocity_m_s
    pad = int(np.ceil(taus.max() * fs)) + 64
    n_tot = n + 2 * pad

    s0 = _bandlimited_noise(rng, n_tot, fs, cfg.source_band_hz) * _tap_envelope(rng, n_tot, fs, cfg.tap_rate_hz)
    spec = np.fft.rfft(s0)
    f = np.fft.rfftfreq(n_tot, 1 / fs)
    clean = np.empty((len(sensors), n))
    for k in range(len(sensors)):
        shifted = np.fft.irfft(spec * np.exp(-2j * np.pi * f * taus[k]), n_tot)
        clean[k] = shifted[pad : pad + n] / max(dists[k], 1.0)

    noise = np.empty_like(clean)
    nf = np.fft.rfftfreq(n, 1 / fs)
    for k in range(len(sensors)):
        w = rng.standard_normal(n)
        if cfg.noise_type == "flood":
            sp = np.fft.rfft(w)
            sp[1:] /= np.sqrt(np.maximum(nf[1:], 1.0) / 50.0)  # ~1/f^0.5 amplitude (pink-ish)
            w = np.fft.irfft(sp, n)
        elif cfg.noise_type == "generator":
            t = np.arange(n) / fs
            hum = sum(
                (1.0 / h) * np.cos(2 * np.pi * cfg.generator_fundamental_hz * h * t + rng.uniform(0, 2 * np.pi))
                for h in range(1, 13)
                if cfg.generator_fundamental_hz * h < fs / 2
            )
            w = w + 3.0 * hum
        noise[k] = w
    if cfg.noise_only:
        clean = np.zeros_like(clean)
    p_sig = band_power(clean, fs, *cfg.band_hz)
    p_noi = band_power(noise, fs, *cfg.band_hz)
    scale = (
        np.ones(len(sensors)) / np.sqrt(p_noi)
        if cfg.noise_only
        else np.sqrt(p_sig / (p_noi * 10 ** (cfg.snr_db / 10.0)))
    )
    data = clean + noise * scale[:, None]

    rec = Recording(
        fs_hz=fs,
        sensors=sensors,
        data=data,
        units="arbitrary",
        meta={
            "synthetic": True,
            "seed": cfg.seed,
            "noise_type": cfg.noise_type,
            "snr_db": cfg.snr_db,
            "snr_definition": "in-band signal power / in-band noise power, whole record, per channel",
        },
    )
    validate_recording(rec)
    truth = {
        "source_m": [float(v) for v in src],
        "velocity_m_s": cfg.velocity_m_s,
        "arrival_times_s": [float(t) for t in taus],
        "snr_db": cfg.snr_db,
        "seed": cfg.seed,
    }
    return rec, truth
