"""Part B API (ITERATION_007): scenes and the editable feature sheet. Local only, same hardening as the Part A API.

Every error is typed (code + message); bodies are size-capped by the app middleware; nothing is fetched from outside.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from collections import OrderedDict
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, model_validator

from .. import errors as E
from ..limitations import DECISION_SUPPORT, LIMITATIONS
from ..perception import model as PM
from ..perception import service as PS
from ..structure import features as F
from ..structure import removal as R
from ..structure import routes as RT
from ..structure import shoring as SH
from ..structure.generator import CASES, generate
from ..structure.scene import Scene

router = APIRouter(prefix="/api/structure")
MAX_STRUCTURES = 16
_lock = threading.Lock()
_store: OrderedDict[str, dict] = OrderedDict()
_analysis_slot = threading.BoundedSemaphore(1)  # a full analysis is minutes of LP work at worst: one at a time
_perceive_slot = threading.BoundedSemaphore(2)  # photo reading: at most two at once
_slots = threading.BoundedSemaphore(2)  # scene validation runs optimisation problems: at most two at once
_SID = re.compile(r"^[0-9a-f]{32}$")
NOTICE = "Decision support only. Scenes here are simulated or entered; nothing is an engineering approval."


class SceneRequest(BaseModel):
    case: str | None = Field(None, max_length=40)
    seed: int = Field(0, ge=0, le=2**31 - 1)
    scene: dict | None = None

    @model_validator(mode="after")
    def _one_source(self):
        if (self.case is None) == (self.scene is None):
            raise ValueError("give either 'case' or 'scene'")
        return self


class SheetEdit(BaseModel):
    field: str = Field(max_length=40)
    value: StrictStr | StrictFloat | StrictInt | StrictBool | None = None
    unit: str | None = Field(None, max_length=16)
    source: Literal["manual", "ai"] = "manual"
    confidence: StrictFloat | StrictInt | None = None
    updated_by: str = Field("operator", max_length=64)


class PerceiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n_patches: StrictInt = Field(ge=PS.MIN_PATCHES, le=PS.MAX_PATCHES)
    size: StrictInt = PS.PATCH
    patches_b64: StrictStr = Field(max_length=PS.MAX_PATCHES * PS.PATCH * PS.PATCH * 4 + 64)
    threshold: StrictFloat | StrictInt = PS.DEFAULT_THRESHOLD
    # ITERATION_014: where the patches came from in the photo's tile grid (all three or none; validated in the service)
    grid_cols: StrictInt | None = None
    grid_rows: StrictInt | None = None
    tile_ids: list[StrictInt] | None = Field(default=None, max_length=PS.MAX_PATCHES)


_perceiver = None
_perceiver_lock = threading.Lock()


def _model():
    global _perceiver
    with _perceiver_lock:
        if _perceiver is None:
            _perceiver = PM.load()
        return _perceiver


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    runs: StrictInt = Field(200, ge=10, le=R.MAX_RUNS)
    seed: StrictInt = Field(0, ge=0, le=2**31 - 1)


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    element_id: str = Field(max_length=64, pattern=r"^[A-Za-z0-9_.\-]{1,64}$")
    mu: StrictFloat | StrictInt = Field(0.6, ge=0.05, le=R.WHATIF_MU_MAX)


class RoutesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    runs: StrictInt = Field(100, ge=10, le=R.MAX_RUNS)
    seed: StrictInt = Field(0, ge=0, le=2**31 - 1)
    k: StrictInt = Field(5, ge=1, le=RT.MAX_ROUTES)
    voxel_m: StrictFloat | StrictInt = Field(RT.DEFAULT_VOXEL_M, ge=RT.MIN_VOXEL_M, le=RT.MAX_VOXEL_M)
    width_m: StrictFloat | StrictInt = Field(RT.DEFAULT_WIDTH_M, ge=0.2, le=2.0)
    height_m: StrictFloat | StrictInt = Field(RT.DEFAULT_HEIGHT_M, ge=0.2, le=2.0)
    retreat_width_m: StrictFloat | StrictInt = Field(RT.DEFAULT_RETREAT_WIDTH_M, ge=0.2, le=3.0)
    zone_radius_m: StrictFloat | StrictInt = Field(0.5, ge=0.1, le=5.0)
    victim_m: list[StrictFloat | StrictInt] | None = Field(None, min_length=3, max_length=3)
    weights: dict[str, StrictFloat | StrictInt] | None = Field(None, max_length=8)
    speeds_m_s: (
        dict[str, Annotated[StrictFloat | StrictInt, Field(ge=RT.SPEED_BOUNDS[0], le=RT.SPEED_BOUNDS[1])]] | None
    ) = Field(None, max_length=3)


class ShoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    element_id: str = Field(max_length=64, pattern=r"^[A-Za-z0-9_.\-]{1,64}$")
    rescuer_kg: StrictFloat | StrictInt = Field(SH.RESCUER_KG_DEFAULT, ge=0, le=400)
    aftershock_pct: StrictFloat | StrictInt = Field(SH.AFTERSHOCK_FRAC_DEFAULT * 100, ge=0, le=50)
    target_fos: StrictFloat | StrictInt = Field(SH.TARGET_FOS_DEFAULT, ge=1.2, le=5.0)
    max_props: StrictInt = Field(6, ge=0, le=SH.MAX_PROPS)


class SheetImport(BaseModel):
    sheet: dict


def _get(sid: str) -> dict:
    with _lock:
        item = _store.get(sid) if _SID.fullmatch(sid) else None
        if item is not None:
            _store.move_to_end(sid)
    if item is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "unknown structure"})
    return item


def _payload(sid: str, item: dict) -> dict:
    sc: Scene = item["scene"]
    return {
        "structure_id": sid,
        "scene": {
            "summary": sc.summary(),
            "ground_z": sc.ground_z,
            "elements": [
                {
                    "id": e.id,
                    "kind": e.kind,
                    "material": e.material,
                    "mass_kg": round(e.mass_kg, 1),
                    "vertices": [[round(float(c), 4) for c in v] for v in e.vertices],
                }
                for e in sc.elements
            ],
            "cavity": None if not sc.cavity else {"min": list(sc.cavity[0]), "max": list(sc.cavity[1])},
            "victim_m": None if not sc.victim_m else list(sc.victim_m),
        },
        "warnings": item["warnings"],
        "truth": sc.truth,  # designated truth of generated test cases only; the UI labels it as a test overlay
        "sheet": item["sheet"].view(),
        "notice": NOTICE,
    }


@router.get("/cases")
def cases():
    return {"cases": [{"name": k, "description": v} for k, v in CASES.items()], "notice": NOTICE}


@router.get("/limitations")
def limitations():
    return {"decision_support": DECISION_SUPPORT, "limitations": LIMITATIONS}


@router.get("/schema")
def schema():
    return {"fields": F.schema(), "core_fields": list(F.CORE_FIELDS)}


@router.post("/scene")
def make_scene(req: SceneRequest):
    if not _slots.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "server busy, try again"})
    try:
        sc = generate(req.case, req.seed) if req.case is not None else Scene.from_dict(req.scene, allow_truth=False)
        warnings = sc.validate()  # cached: the scene was already checked once when it was built
    finally:
        _slots.release()
    sid = uuid.uuid4().hex
    item = {"scene": sc, "sheet": F.Sheet(), "warnings": warnings}
    with _lock:
        _store[sid] = item
        while len(_store) > MAX_STRUCTURES:
            _store.popitem(last=False)
    return _payload(sid, item)


@router.get("/{sid}")
def get_structure(sid: str):
    return _payload(sid, _get(sid))


@router.patch("/{sid}/sheet")
def patch_sheet(sid: str, edit: SheetEdit):
    item = _get(sid)
    with _lock:
        item["sheet"].set(
            edit.field,
            edit.value,
            unit=edit.unit,
            source=edit.source,
            confidence=edit.confidence,
            updated_by=edit.updated_by,
        )
        return item["sheet"].view()


@router.post("/{sid}/sheet/undo")
def undo_sheet(sid: str):
    item = _get(sid)
    with _lock:
        item["sheet"].undo()
        return item["sheet"].view()


@router.get("/{sid}/sheet/export")
def export_sheet(sid: str):
    item = _get(sid)
    with _lock:
        return item["sheet"].export()


@router.post("/{sid}/sheet/import")
def import_sheet(sid: str, body: SheetImport):
    item = _get(sid)
    new = F.Sheet.from_export(body.sheet)  # validated in full before anything is replaced
    with _lock:
        item["sheet"].replace_all(new)
        return item["sheet"].view()


@router.post("/{sid}/perceive")
def perceive_photo(sid: str, req: PerceiveRequest):
    """Suggest feature-sheet values from photo patches. Suggestions only: nothing is written to the sheet here."""
    _get(sid)
    if not _perceive_slot.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "server busy, try again"})
    try:
        given = [req.grid_cols is not None, req.grid_rows is not None, req.tile_ids is not None]
        if any(given) and not all(given):
            raise HTTPException(
                status_code=422,
                detail={"code": E.BAD_PARAMETER, "message": "grid_cols, grid_rows and tile_ids go together"},
            )
        grid = PS.validate_grid(req.grid_cols, req.grid_rows, req.tile_ids, req.n_patches) if all(given) else None
        patches = PS.decode_patches(req.patches_b64, req.n_patches, req.size)
        out = PS.perceive(_model(), patches, float(req.threshold), grid=grid)
    finally:
        _perceive_slot.release()
    out["structure_id"] = sid
    return out


@router.post("/{sid}/analyze")
def analyze_structure(sid: str, req: AnalyzeRequest | None = None):
    """Keystone map and removal ranking (screening estimate on simulated or entered data)."""
    req = req or AnalyzeRequest()
    item = _get(sid)
    if not _analysis_slot.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "an analysis is already running"})
    try:
        with _lock:
            fields = {k: dict(v) for k, v in item["sheet"].fields.items()}
        key = (json.dumps(fields, sort_keys=True), req.runs, req.seed)
        cached = item.get("analysis_cache")
        if cached and cached[0] == key:
            result = cached[1]  # same scene, sheet, runs and seed: no need to solve again
        else:
            result = R.analyze(item["scene"], fields, runs=req.runs, seed=req.seed)
            item["analysis_cache"] = (key, result)
    finally:
        _analysis_slot.release()
    return {"structure_id": sid, **result}


@router.post("/{sid}/whatif")
def whatif_structure(sid: str, req: WhatIfRequest):
    """Virtually remove one element and list what loses support."""
    item = _get(sid)
    if not _analysis_slot.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "an analysis is already running"})
    try:
        result = R.whatif(item["scene"], req.element_id, float(req.mu))
    finally:
        _analysis_slot.release()
    return {"structure_id": sid, **result}


@router.post("/{sid}/routes")
def route_structure(sid: str, req: RoutesRequest | None = None):
    """Ranked routes from an open entry of the cavity to the victim zone (screening estimate, decision support only)."""
    req = req or RoutesRequest()
    item = _get(sid)
    if not _analysis_slot.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "an analysis is already running"})
    try:
        with _lock:
            fields = {k: dict(v) for k, v in item["sheet"].fields.items()}
        key = (json.dumps(fields, sort_keys=True), req.runs, req.seed)
        cached = item.get("analysis_cache")
        if cached and cached[0] == key:
            an = cached[1]
        else:
            an = R.analyze(item["scene"], fields, runs=req.runs, seed=req.seed)
            item["analysis_cache"] = (key, an)
        risk = {e["id"]: float(e["p_keystone"]) for e in an["elements"]}
        result = RT.find_routes(
            item["scene"],
            risk,
            low_confidence=bool(an["low_confidence_inputs"]),
            victim=tuple(float(c) for c in req.victim_m) if req.victim_m else None,
            zone_radius_m=float(req.zone_radius_m),
            k=req.k,
            vox=float(req.voxel_m),
            width=float(req.width_m),
            height=float(req.height_m),
            retreat_width=float(req.retreat_width_m),
            weights={a: float(b) for a, b in req.weights.items()} if req.weights else None,
            speeds={a: float(b) for a, b in req.speeds_m_s.items()} if req.speeds_m_s else None,
        )
    finally:
        _analysis_slot.release()
    return {
        "structure_id": sid,
        **result,
        "keystone_notice": an["notice"],
        "damage_table_status": an["damage_table_status"],
    }


@router.post("/{sid}/shore")
def shore_structure(sid: str, req: ShoreRequest):
    """Factor of Safety of one beam-like element before and after suggested props (screening estimate)."""
    item = _get(sid)
    if not _analysis_slot.acquire(blocking=False):
        raise HTTPException(status_code=503, detail={"code": E.BUSY, "message": "an analysis is already running"})
    try:
        with _lock:
            fields = {k: dict(v) for k, v in item["sheet"].fields.items()}
        cached = item.get("analysis_cache")  # reuse a keystone analysis if one was run; never start one here
        risk = {e["id"]: float(e["p_keystone"]) for e in cached[1]["elements"]} if cached else None
        result = SH.shore(
            item["scene"],
            req.element_id,
            fields,
            rescuer_kg=float(req.rescuer_kg),
            aftershock_frac=float(req.aftershock_pct) / 100.0,
            target=float(req.target_fos),
            max_props=req.max_props,
            support_risk=risk,
        )
    finally:
        _analysis_slot.release()
    return {"structure_id": sid, **result}
