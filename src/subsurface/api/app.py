"""Local FastAPI service (no network access beyond the loopback interface by default).

Security posture (ITERATION_001 requirements): binds 127.0.0.1; no CORS; same-origin check on unsafe
methods; upload size caps; NPZ parsed with allow_pickle=False; typed errors; generic 500s; CSP header.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import asdict
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import numpy as np
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import errors as E
from ..detection import dataset as ds
from ..detection.analyze import analyze as analyze_recording
from ..detection.detector import Detector
from ..localization.pipeline import LocalizeConfig, localize
from ..localization.synth import SynthConfig, default_sensors, generate
from ..localization.tdoa import TdoaConfig
from ..localization.types import MAX_FILE_BYTES, Recording, Sensor, load_recording_npz
from . import structure as structure_api

NOTICE = "Decision-support estimate from a prototype. Not a certified safety assessment."
MAX_RECORDINGS = 32
MAX_RESULTS = 64
MAX_STORE_BYTES = 256 * 1024 * 1024
MAX_BODY_BYTES = MAX_FILE_BYTES + 1024 * 1024  # multipart framing overhead
MAX_STRUCTURE_BODY_BYTES = 2 * 1024 * 1024  # Part B scenes and sheets are small JSON documents
ALLOWED_HOSTS = {"127.0.0.1:8765", "localhost:8765"}  # exact Host values (anti DNS-rebinding)
_localize_slots = threading.BoundedSemaphore(2)

app = FastAPI(
    title="SUB-SURFACE local API", version="0.1.0", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json"
)
_lock = threading.Lock()
_recordings: OrderedDict[str, tuple[Recording, dict | None]] = OrderedDict()
_results: OrderedDict[str, dict] = OrderedDict()


def _bytes_of(item) -> int:
    rec = item[0] if isinstance(item, tuple) else None
    return int(rec.data.nbytes) if rec is not None else 0


def _put(store: OrderedDict, key: str, value, cap: int) -> None:
    with _lock:
        store[key] = value
        while len(store) > cap or (store is _recordings and sum(map(_bytes_of, store.values())) > MAX_STORE_BYTES):
            if len(store) <= 1:
                break
            store.popitem(last=False)


class SynthRequest(BaseModel):
    x_m: float = Field(3.0, ge=-50, le=50)
    y_m: float = Field(-2.0, ge=-50, le=50)
    depth_m: float = Field(5.0, ge=0.5, le=30)
    snr_db: float = Field(-5.0, ge=-30, le=60)
    noise_type: Literal["white", "flood", "generator"] = "white"
    noise_only: bool = False
    coplanar: bool = False  # flatten the sensor array to z = 0 (demonstrates the depth ambiguity warning)
    seed: int = Field(0, ge=0, le=2**31 - 1)
    velocity_m_s: float = Field(3000.0, ge=300, le=8000)
    duration_s: float = Field(4.0, ge=0.5, le=10)
    fs_hz: float = Field(4000.0, ge=1000, le=16000)
    # ITERATION_002 scenarios (held-out ESC-50 fold 5 audio on the synthetic geometry); "legacy" = ITERATION_001 demo
    scenario: Literal[
        "legacy", "knock_synth", "knock_real", "decoy_generator", "decoy_clutter", "noise_only"
    ] = "legacy"


class LocalizeRequest(BaseModel):
    recording_id: str = Field(max_length=64)
    band_low_hz: float = Field(40.0, gt=0, le=8000)
    band_high_hz: float = Field(800.0, gt=0, le=8000)
    velocity_mean_m_s: float = Field(3000.0, ge=300, le=8000)
    velocity_std_m_s: float = Field(300.0, gt=0, le=4000)


def _summary(rid: str, rec: Recording, truth: dict | None) -> dict:
    return {
        "recording_id": rid,
        "fs_hz": rec.fs_hz,
        "n_samples": rec.n_samples,
        "duration_s": rec.n_samples / rec.fs_hz,
        "sensors": [{"id": s.id, "position_m": list(s.position_m), "type": s.type} for s in rec.sensors],
        "ground_truth": truth,
        "input_hash": rec.content_hash(),
        "notice": NOTICE,
    }


async def _guard(request: Request, call_next):
    host = request.headers.get("host", "")
    if host not in ALLOWED_HOSTS:
        return JSONResponse({"code": "FORBIDDEN_HOST", "message": "unexpected Host header"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != host:
            return JSONResponse(
                {"code": "FORBIDDEN_ORIGIN", "message": "cross-origin request refused"}, status_code=403
            )
        try:
            length = int(request.headers.get("content-length", "0") or 0)
        except ValueError:
            length = -1
        limit = MAX_STRUCTURE_BODY_BYTES if request.url.path.startswith("/api/structure") else MAX_BODY_BYTES
        if length < 0 or length > limit:
            return JSONResponse({"code": E.FILE_TOO_LARGE, "message": "request body too large"}, status_code=413)
        if "content-length" not in request.headers and request.headers.get("transfer-encoding"):
            return JSONResponse({"code": E.FILE_TOO_LARGE, "message": "chunked bodies not accepted"}, status_code=411)
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001 - headers must also cover error responses
        return JSONResponse({"code": "INTERNAL_ERROR", "message": "internal error"}, status_code=500)


@app.middleware("http")
async def security(request: Request, call_next):
    resp = await _guard(request, call_next)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return resp


@app.exception_handler(E.SubSurfaceError)
async def _typed(_: Request, exc: E.SubSurfaceError):
    return JSONResponse({"code": exc.code, "message": exc.message}, status_code=422)


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, exc: RequestValidationError):
    """FastAPI's default answer echoes the offending input, which cannot be serialised for NaN or Infinity (a 500).
    Answer with the location and message only: no input is echoed."""
    detail = [
        {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", "invalid")), "type": str(e.get("type", ""))}
        for e in exc.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


@app.exception_handler(Exception)
async def _generic(_: Request, exc: Exception):  # never leak internals
    return JSONResponse({"code": "INTERNAL_ERROR", "message": "internal error"}, status_code=500)


@app.get("/api/health")
def health():
    return {"status": "ok", "notice": NOTICE}


def _flat(sensors):
    return [Sensor(s.id, (s.position_m[0], s.position_m[1], 0.0), s.type) for s in sensors]


@app.post("/api/synth")
def synth(req: SynthRequest):
    cfg = SynthConfig(
        source_m=(req.x_m, req.y_m, -req.depth_m),
        snr_db=req.snr_db,
        noise_type=req.noise_type,
        seed=req.seed,
        velocity_m_s=req.velocity_m_s,
        duration_s=req.duration_s,
        fs_hz=req.fs_hz,
        noise_only=req.noise_only,
        sensors=_flat(default_sensors()) if req.coplanar else None,
    )
    if req.scenario != "legacy":
        if req.scenario in ("knock_real", "decoy_clutter") and not ds.bank_available():
            raise E.InputValidationError(
                "ESC-50 clip bank missing: run scripts/build_clip_bank.py", code=E.BANK_MISSING
            )
        case = ds.make_case(req.scenario, req.seed, "test", snr_db=None if req.scenario == "noise_only" else req.snr_db)
        rid = uuid.uuid4().hex
        _put(_recordings, rid, (case.rec, case.truth), MAX_RECORDINGS)
        return _summary(rid, case.rec, case.truth)
    rec, truth = generate(cfg)
    if req.noise_only:
        truth = {**truth, "source_m": None}
    rid = uuid.uuid4().hex
    _put(_recordings, rid, (rec, truth), MAX_RECORDINGS)
    return _summary(rid, rec, truth)


@app.post("/api/recordings")
async def upload(file: UploadFile = File(...)):
    blob = await file.read(MAX_FILE_BYTES + 1)
    if len(blob) > MAX_FILE_BYTES:
        raise E.InputValidationError("file too large", code=E.FILE_TOO_LARGE)
    rec = load_recording_npz(blob)
    rid = uuid.uuid4().hex
    _put(_recordings, rid, (rec, None), MAX_RECORDINGS)
    return _summary(rid, rec, None)


def _get_recording(rid: str) -> tuple[Recording, dict | None]:
    with _lock:
        item = _recordings.get(rid)
    if item is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "unknown recording"})
    return item


@app.get("/api/recordings/{rid}/channel/{k}")
def channel(rid: str, k: int, max_points: int = 1500):
    rec, _ = _get_recording(rid)
    if not (0 <= k < rec.n_channels):
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "unknown channel"})
    max_points = int(np.clip(max_points, 100, 5000))
    x = rec.data[k]
    n = x.shape[0]
    step = max(1, n // max_points)
    blocks = n // step
    xb = x[: blocks * step].reshape(blocks, step)  # min/max decimation keeps transients visible
    t = (np.arange(blocks) * step + step / 2) / rec.fs_hz
    spec = np.abs(np.fft.rfft(x - x.mean())) / n
    f = np.fft.rfftfreq(n, 1 / rec.fs_hz)
    sstep = max(1, len(f) // 800)
    return {
        "t_s": t.tolist(),
        "min": xb.min(axis=1).tolist(),
        "max": xb.max(axis=1).tolist(),
        "freq_hz": f[::sstep].tolist(),
        "magnitude": spec[::sstep].tolist(),
    }


@app.post("/api/localize")
def run_localize(req: LocalizeRequest):
    rec, truth = _get_recording(req.recording_id)
    if not _localize_slots.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "analysis busy, retry shortly"})
    try:
        return _run(req, rec, truth)
    finally:
        _localize_slots.release()


def _run(req: LocalizeRequest, rec: Recording, truth: dict | None) -> dict:
    cfg = LocalizeConfig(
        band_hz=(req.band_low_hz, req.band_high_hz),
        tdoa=TdoaConfig(v_prior=(req.velocity_mean_m_s, req.velocity_std_m_s)),
    )
    gt = truth["source_m"] if truth and truth.get("source_m") else None
    res = localize(rec, cfg, ground_truth=gt)
    out = asdict(res)
    rid = uuid.uuid4().hex
    out["result_id"] = rid
    out["recording_id"] = req.recording_id
    out["notice"] = NOTICE
    _put(_results, rid, out, MAX_RESULTS)
    return out


_detector: Detector | None = None


def _get_detector() -> Detector | None:
    global _detector
    if _detector is None:
        try:
            _detector = Detector.load()
        except (E.SubSurfaceError, OSError):
            return None
    return _detector


class AnalyzeRequest(LocalizeRequest):
    mode: Literal["strict", "sensitive", "recall"] = "recall"


@app.post("/api/analyze")
def run_analyze(req: AnalyzeRequest):
    rec, truth = _get_recording(req.recording_id)
    if not _localize_slots.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "analysis busy, retry shortly"})
    try:
        cfg = LocalizeConfig(
            band_hz=(req.band_low_hz, req.band_high_hz),
            tdoa=TdoaConfig(v_prior=(req.velocity_mean_m_s, req.velocity_std_m_s)),
        )
        gt = truth["source_m"] if truth and truth.get("source_m") else None
        out = analyze_recording(rec, _get_detector(), cfg, ground_truth=gt, mode=req.mode)
    finally:
        _localize_slots.release()
    rid = uuid.uuid4().hex
    out.update(result_id=rid, recording_id=req.recording_id, notice=NOTICE)
    _put(_results, rid, out, MAX_RESULTS)
    return out


@app.get("/api/results/{rid}")
def get_result(rid: str):
    with _lock:
        out = _results.get(rid)
    if out is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "unknown result"})
    return out


app.include_router(structure_api.router)

_dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="ui")


def main() -> None:  # pragma: no cover
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="info")


if __name__ == "__main__":  # pragma: no cover
    main()
