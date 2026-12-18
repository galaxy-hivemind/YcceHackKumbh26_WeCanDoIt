"""Data contracts for localization (Recording v1, LocalizationResult v1).

Frame: right-handed, metres, +Z up, ground surface at z = 0, buried sources at z < 0.
Depth = -z. All times in seconds.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, field

import numpy as np

from .. import errors as E

MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024
MAX_CHANNELS = 32
MAX_SAMPLES = 300_000
MAX_ABS_POSITION_M = 200.0
MAX_ABS_AMPLITUDE = 1e12
MIN_CHANNELS = 4


@dataclass(frozen=True)
class Sensor:
    id: str
    position_m: tuple[float, float, float]
    type: str = "geophone"


@dataclass
class Recording:
    """N-channel recording. ``data`` has shape (N, T), float64, finite."""

    fs_hz: float
    sensors: list[Sensor]
    data: np.ndarray
    units: str = "arbitrary"
    meta: dict = field(default_factory=dict)

    @property
    def n_channels(self) -> int:
        return self.data.shape[0]

    @property
    def n_samples(self) -> int:
        return self.data.shape[1]

    def positions(self) -> np.ndarray:
        return np.array([s.position_m for s in self.sensors], dtype=float)

    def content_hash(self) -> str:
        h = hashlib.sha256()
        h.update(np.ascontiguousarray(self.data).tobytes())
        h.update(np.ascontiguousarray(self.positions()).tobytes())
        h.update(repr(float(self.fs_hz)).encode())
        return h.hexdigest()


def validate_recording(rec: Recording) -> None:
    """Raise InputValidationError with a distinct code for each failure class."""
    d = rec.data
    if not isinstance(d, np.ndarray) or d.ndim != 2:
        raise E.InputValidationError("data must be a 2-D array (channels x samples)", code=E.SHAPE_MISMATCH)
    n, t = d.shape
    if n < MIN_CHANNELS:
        raise E.InputValidationError(
            f"need at least {MIN_CHANNELS} channels for 3-D TDOA, got {n}", code=E.TOO_FEW_CHANNELS
        )
    if n > MAX_CHANNELS or t > MAX_SAMPLES or t < 16 or n * t > MAX_ELEMENTS:
        raise E.InputValidationError(f"unsupported size: {n} channels x {t} samples", code=E.SHAPE_MISMATCH)
    if len(rec.sensors) != n:
        raise E.InputValidationError(
            f"{len(rec.sensors)} sensors declared but {n} channels present", code=E.SHAPE_MISMATCH
        )
    if not (np.isfinite(rec.fs_hz) and rec.fs_hz > 0):
        raise E.InputValidationError("sample rate must be a positive finite number", code=E.BAD_SAMPLE_RATE)
    if not np.all(np.isfinite(d)):
        raise E.InputValidationError("data contains NaN or Inf", code=E.NON_FINITE_DATA)
    pos = rec.positions()
    if pos.shape != (n, 3) or not np.all(np.isfinite(pos)):
        raise E.InputValidationError("sensor positions must be finite (x, y, z)", code=E.BAD_SENSOR_POSITION)
    if np.any(np.abs(pos) > MAX_ABS_POSITION_M):
        raise E.InputValidationError(f"sensor position outside +/-{MAX_ABS_POSITION_M:g} m", code=E.BAD_SENSOR_POSITION)
    if np.max(np.abs(d)) > MAX_ABS_AMPLITUDE:
        raise E.InputValidationError(f"sample magnitude above {MAX_ABS_AMPLITUDE:g}", code=E.NUMERIC_RANGE)
    if len({s.id for s in rec.sensors}) != n:
        raise E.InputValidationError("duplicate sensor ids", code=E.DUPLICATE_SENSORS)
    dmin = min(float(np.linalg.norm(pos[i] - pos[j])) for i in range(n) for j in range(i + 1, n))
    if dmin < 1e-6:
        raise E.InputValidationError("two sensors share the same position", code=E.DUPLICATE_SENSORS)


def recording_to_npz_bytes(rec: Recording) -> bytes:
    """Serialise to the Recording v1 NPZ container (uncompressed, no pickle)."""
    buf = io.BytesIO()
    meta = {
        "schema": "recording.v1",
        "units": rec.units,
        "sensors": [{"id": s.id, "type": s.type} for s in rec.sensors],
        "meta": rec.meta,
    }
    np.savez(
        buf,
        data=rec.data.astype(np.float64),
        fs=np.float64(rec.fs_hz),
        sensor_positions=rec.positions(),
        meta_json=np.array(json.dumps(meta)),
    )
    return buf.getvalue()


ALLOWED_MEMBERS = {"data.npy", "fs.npy", "sensor_positions.npy", "meta_json.npy"}
MAX_ELEMENTS = 4_000_000  # channels x samples


def _check_member_headers(blob: bytes) -> None:
    """Reject unexpected zip members and oversized arrays from their .npy headers, before any allocation.

    Unexpected member names are refused outright: numpy resolves ``npz["data"]`` through a name table that a
    raw member called ``data`` could hijack, so the member we checked would not be the one loaded."""
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            names = {i.filename for i in z.infolist()}
            if not names <= ALLOWED_MEMBERS:
                raise E.InputValidationError("unexpected member in NPZ file", code=E.BAD_FILE_FORMAT)
            shapes = {}
            for name in sorted(names):
                with z.open(name) as fh:
                    version = np.lib.format.read_magic(fh)
                    reader = (
                        np.lib.format.read_array_header_1_0
                        if version == (1, 0)
                        else np.lib.format.read_array_header_2_0
                    )
                    shape, _, dtype = reader(fh)
                if any(int(k) < 0 for k in shape):
                    raise E.InputValidationError(f"{name} has a negative dimension", code=E.BAD_FILE_FORMAT)
                if dtype.hasobject or dtype.kind not in ("fiu" if name != "meta_json.npy" else "U"):
                    raise E.InputValidationError(f"{name} has an unsupported dtype", code=E.BAD_FILE_FORMAT)
                declared = int(np.prod(shape, dtype=object)) * dtype.itemsize  # Python ints: no overflow
                if declared > z.getinfo(name).file_size:
                    raise E.InputValidationError(
                        f"{name} header claims more data than the file holds", code=E.BAD_FILE_FORMAT
                    )
                if name in ("fs.npy", "meta_json.npy") and shape != ():
                    raise E.InputValidationError(f"{name} must be a scalar", code=E.BAD_FILE_FORMAT)
                shapes[name] = shape
    except E.SubSurfaceError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise E.InputValidationError("could not read array headers", code=E.BAD_FILE_FORMAT) from exc
    d = shapes.get("data.npy")
    if d is not None and (len(d) != 2 or d[0] > MAX_CHANNELS or d[1] > MAX_SAMPLES or d[0] * d[1] > MAX_ELEMENTS):
        raise E.InputValidationError(f"unsupported data shape {d}", code=E.SHAPE_MISMATCH)
    p = shapes.get("sensor_positions.npy")
    if p is not None and (len(p) != 2 or p[0] > MAX_CHANNELS or p[1] != 3):
        raise E.InputValidationError(f"unsupported sensor_positions shape {p}", code=E.SHAPE_MISMATCH)


def load_recording_npz(blob: bytes) -> Recording:
    """Parse a Recording v1 NPZ safely (no pickle, size-capped, zip-bomb checked)."""
    if len(blob) > MAX_FILE_BYTES:
        raise E.InputValidationError("file too large", code=E.FILE_TOO_LARGE)
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            total = sum(i.file_size for i in z.infolist())
            if total > MAX_UNCOMPRESSED_BYTES:
                raise E.InputValidationError("uncompressed size too large", code=E.FILE_TOO_LARGE)
        _check_member_headers(blob)
        npz = np.load(io.BytesIO(blob), allow_pickle=False)
        keys = set(npz.files)
    except E.SubSurfaceError:
        raise
    except Exception as exc:  # noqa: BLE001 - any parser failure is a bad file, not a crash
        raise E.InputValidationError("not a valid NPZ file", code=E.BAD_FILE_FORMAT) from exc
    for k in ("data", "fs", "sensor_positions"):
        if k not in keys:
            raise E.InputValidationError(f"missing field '{k}'", code=E.MISSING_FIELD)
    try:
        _check_member_headers(blob)  # shapes/dtypes checked BEFORE any array is materialised
        data = np.asarray(npz["data"])
        if data.dtype.kind not in "fiu":
            raise E.InputValidationError("data must be numeric", code=E.BAD_FILE_FORMAT)
        data = data.astype(np.float64)
        fs = float(np.asarray(npz["fs"]).reshape(()))
        pos = np.asarray(npz["sensor_positions"], dtype=float)
        meta = {}
        if "meta_json" in keys:
            raw = str(np.asarray(npz["meta_json"]).reshape(()))
            if len(raw) > 100_000:
                raise E.InputValidationError("metadata too large", code=E.FILE_TOO_LARGE)
            meta = json.loads(raw)
    except E.SubSurfaceError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise E.InputValidationError("could not decode recording fields", code=E.BAD_FILE_FORMAT) from exc
    if pos.ndim != 2 or pos.shape[1] != 3:
        raise E.InputValidationError("sensor_positions must be (N, 3)", code=E.SHAPE_MISMATCH)
    if not isinstance(meta, dict):
        raise E.InputValidationError("metadata must be a JSON object", code=E.BAD_FILE_FORMAT)
    sens_meta = meta.get("sensors", [])
    if not isinstance(sens_meta, list):
        raise E.InputValidationError("metadata 'sensors' must be a list", code=E.BAD_FILE_FORMAT)
    if pos.shape[0] > MAX_CHANNELS:
        raise E.InputValidationError("too many sensors", code=E.SHAPE_MISMATCH)
    sensors = []
    for i in range(pos.shape[0]):
        sm = sens_meta[i] if i < len(sens_meta) and isinstance(sens_meta[i], dict) else {}
        sensors.append(
            Sensor(
                id=str(sm.get("id", f"S{i + 1}"))[:64],
                position_m=tuple(float(v) for v in pos[i]),
                type=str(sm.get("type", "geophone"))[:32],
            )
        )
    rec = Recording(
        fs_hz=fs,
        sensors=sensors,
        data=data,
        units=str(meta.get("units", "arbitrary"))[:32],
        meta=meta.get("meta", {}) if isinstance(meta, dict) and isinstance(meta.get("meta"), dict) else {},
    )
    validate_recording(rec)
    return rec


@dataclass
class PairDelay:
    i: int
    j: int
    tau_s: float  # arrival time at i minus arrival time at j
    psr: float
    sigma_s: float
    used: bool
    reason: str = ""


@dataclass
class LocalizationResult:
    status: str  # DETECTED | NO_DETECTION | INSUFFICIENT_DATA | INVALID_INPUT
    reasons: list[str]
    estimate_m: list[float] | None = None
    covariance_m2: list[list[float]] | None = None
    credible_region: dict | None = None
    detection_confidence: float | None = None
    velocity_m_s: float | None = None
    normalized_residual: float | None = None
    pair_delays: list[PairDelay] = field(default_factory=list)
    qc: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cloud: dict | None = None
    versions: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)
    input_hash: str = ""
    runtime_s: float = 0.0
    ground_truth_m: list[float] | None = None
    error_m: float | None = None
