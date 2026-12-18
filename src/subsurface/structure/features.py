"""Editable feature sheet for Part B (ITERATION_007).

Each value carries its provenance: ``source`` (manual | ai | edited), ``confidence`` 0..1, who and when. A soldier can
overrule anything; contradictions between fields are reported as warnings and never silently overwrite a value.
Surface features only: hidden damage cannot be seen, and values marked ``ai`` are suggestions.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from datetime import UTC, datetime

from .. import errors as E

MAX_LOG = 1000
MAX_EXPORT_BYTES = 256 * 1024
SOURCES = ("manual", "ai", "edited")

# key -> definition. kind: enum | number | bool. Numeric fields have one fixed unit (a different unit is refused).
FIELDS: dict[str, dict] = {
    "material": {
        "label": "Material",
        "kind": "enum",
        "values": ["concrete", "reinforced_concrete", "masonry", "steel", "timber", "mixed"],
    },
    "edge_condition": {
        "label": "Edges",
        "kind": "enum",
        "values": ["sharp", "chipped", "rounded", "broken", "unknown"],
    },
    "tilt_deg": {"label": "Tilt from vertical", "kind": "number", "unit": "deg", "min": 0.0, "max": 90.0},
    "tilt_direction_deg": {
        "label": "Tilt direction (0 = north, clockwise)",
        "kind": "number",
        "unit": "deg",
        "min": 0.0,
        "max": 360.0,
    },
    "crack_width_mm": {"label": "Widest crack", "kind": "number", "unit": "mm", "min": 0.0, "max": 50.0},
    "crack_pattern": {
        "label": "Crack pattern",
        "kind": "enum",
        "values": ["none", "hairline", "diagonal_shear", "vertical", "map"],
    },
    "wall_displacement_mm": {"label": "Wall displacement", "kind": "number", "unit": "mm", "min": 0.0, "max": 2000.0},
    "beam_displacement_mm": {
        "label": "Beam displacement / deflection",
        "kind": "number",
        "unit": "mm",
        "min": 0.0,
        "max": 2000.0,
    },
    "debris_pattern": {
        "label": "Debris pattern",
        "kind": "enum",
        "values": ["stacked", "scattered", "leaning", "pancaked", "interlocked"],
    },
    "spalling": {"label": "Spalling", "kind": "enum", "values": ["none", "minor", "severe"]},
    "exposed_rebar": {"label": "Exposed rebar", "kind": "bool"},
    "corrosion": {"label": "Corrosion", "kind": "enum", "values": ["none", "light", "heavy"]},
    "wetness": {"label": "Wetness / flood", "kind": "enum", "values": ["dry", "damp", "wet", "flooded"]},
    "heat_fire": {"label": "Heat / fire exposure", "kind": "enum", "values": ["none", "heat_exposed", "burned"]},
    "connection_state": {
        "label": "Connections (beam seats, slab-to-wall)",
        "kind": "enum",
        "values": ["intact", "damaged", "failed", "unknown"],
    },
    "void_type": {
        "label": "Void type",
        "kind": "enum",
        "values": ["lean_to", "pancake", "v_shape", "cantilever", "other", "unknown"],
    },
    "trend": {"label": "Is it getting worse?", "kind": "enum", "values": ["growing", "stable", "unknown"]},
}
CORE_FIELDS = (
    "material",
    "crack_pattern",
    "crack_width_mm",
    "tilt_deg",
    "debris_pattern",
    "void_type",
    "connection_state",
)


def _err(msg: str, code: str = E.BAD_FIELD_VALUE) -> E.InputValidationError:
    return E.InputValidationError(msg, code=code)


def schema() -> list[dict]:
    return [{"key": k, **v} for k, v in FIELDS.items()]


def check_value(key: str, value, unit: str | None = None):
    """Validate one value against its field definition and return the cleaned value."""
    d = FIELDS.get(key)
    if d is None:
        raise _err(f"unknown field '{key}'", E.UNKNOWN_FIELD)
    k = d["kind"]
    if k == "enum":
        if not isinstance(value, str) or value not in d["values"]:
            raise _err(f"{key} must be one of {d['values']}")
        if unit not in (None, ""):
            raise _err(f"{key} has no unit")
        return value
    if k == "bool":
        if not isinstance(value, bool):
            raise _err(f"{key} must be true or false")
        if unit not in (None, ""):
            raise _err(f"{key} has no unit")
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _err(f"{key} must be a finite number")
    try:
        float(value)  # a huge integer raises OverflowError
    except OverflowError:
        raise _err(f"{key} is out of range") from None
    if not math.isfinite(float(value)):
        raise _err(f"{key} must be a finite number")
    if unit not in (None, "", d["unit"]):
        raise _err(f"{key} must be given in {d['unit']} (not '{unit}')")
    v = float(value)
    if not (d["min"] <= v <= d["max"]):
        raise _err(f"{key} must be between {d['min']:g} and {d['max']:g} {d['unit']}")
    return v


def _valid_confidence(c) -> bool:
    if isinstance(c, bool) or not isinstance(c, (int, float)):
        return False
    try:
        return 0.0 <= float(c) <= 1.0  # NaN compares false; a huge integer raises OverflowError
    except OverflowError:
        return False


def _clean_text(s, what: str, n: int) -> str:
    if not isinstance(s, str) or len(s) > n or any(ord(c) < 32 for c in s):
        raise _err(f"{what} must be printable text up to {n} characters")
    return s


def consistency_warnings(vals: dict) -> list[dict]:
    """Plain-language contradictions between entered values. Never blocking; the user decides."""
    out: list[dict] = []

    def add(rid: str, msg: str, fields: list[str]) -> None:
        out.append({"id": rid, "severity": "warning", "message": msg, "fields": fields})

    pat, wid, wall = vals.get("crack_pattern"), vals.get("crack_width_mm"), vals.get("wall_displacement_mm")
    if pat in ("diagonal_shear", "vertical", "map") and wid is not None and wid >= 5 and wall is not None and wall == 0:
        add(
            "R1",
            f"Wall displacement is 0 mm but the crack pattern is {pat.replace('_', ' ')} "
            f"with width {wid:g} mm. Check one of them.",
            ["wall_displacement_mm", "crack_pattern", "crack_width_mm"],
        )
    if vals.get("material") == "timber" and vals.get("exposed_rebar") is True:
        add("R2", "Material is timber but exposed rebar is set. Check the material.", ["material", "exposed_rebar"])
    if pat == "none" and wid is not None and wid > 0:
        add("R3", f"Crack pattern is 'none' but the widest crack is {wid:g} mm.", ["crack_pattern", "crack_width_mm"])
    if pat in ("diagonal_shear", "vertical", "map") and wid is not None and wid == 0:
        add(
            "R4",
            f"Crack pattern is {pat.replace('_', ' ')} but the widest crack is 0 mm.",
            ["crack_pattern", "crack_width_mm"],
        )
    if vals.get("material") == "steel" and vals.get("spalling") in ("minor", "severe"):
        add(
            "R5",
            "Spalling is set but the material is steel (spalling is a concrete or masonry effect).",
            ["material", "spalling"],
        )
    if vals.get("tilt_deg") is not None and vals["tilt_deg"] > 0 and vals.get("tilt_direction_deg") is None:
        add("R6", "A tilt is entered without a direction.", ["tilt_deg", "tilt_direction_deg"])
    if (
        vals.get("trend") == "growing"
        and pat in (None, "none")
        and (wid in (None, 0))
        and (wall in (None, 0))
        and vals.get("beam_displacement_mm") in (None, 0)
    ):
        add(
            "R7",
            "Trend is 'growing' but no crack, wall displacement or beam displacement is entered. What is growing?",
            ["trend"],
        )
    return out


class Sheet:
    """Values plus an edit log. ``clock`` is injectable for deterministic tests."""

    def __init__(self, clock: Callable[[], str] | None = None):
        self._clock = clock or (lambda: datetime.now(UTC).isoformat(timespec="seconds"))
        self.fields: dict[str, dict] = {}
        self.log: list[dict] = []  # {seq, field, old (record|None), new (record|None), at, by}
        self._seq = 0

    # ---- editing ------------------------------------------------------------------------------------------------
    def set(
        self,
        key: str,
        value,
        *,
        unit: str | None = None,
        source: str = "manual",
        confidence: float | None = None,
        updated_by: str = "operator",
    ) -> dict:
        """Set (or, with value=None, clear) one field. A manual change to an AI or edited value becomes ``edited``."""
        by = _clean_text(updated_by, "updated_by", 64)
        if key not in FIELDS:
            raise _err(f"unknown field '{key}'", E.UNKNOWN_FIELD)
        if source not in ("manual", "ai"):
            raise _err("source must be 'manual' or 'ai'")
        old = self.fields.get(key)
        if source == "ai" and old is not None and old["source"] in ("manual", "edited"):
            raise _err(f"'{key}' was entered by a person; an AI suggestion cannot overwrite it", E.PROTECTED_VALUE)
        if value is None:
            new = None
        else:
            clean = check_value(key, value, unit)
            if confidence is None:
                if source == "ai":
                    raise _err("an AI suggestion needs a confidence between 0 and 1")
                confidence = 1.0
            if not _valid_confidence(confidence):
                raise _err("confidence must be between 0 and 1")
            eff = source
            if source == "manual" and old is not None and old["source"] in ("ai", "edited"):
                eff = "edited"
            new = {
                "value": clean,
                "unit": FIELDS[key].get("unit"),
                "source": eff,
                "confidence": float(confidence),
                "updated_by": by,
                "updated_at": self._clock(),
            }
        self._record(key, old, new, by)
        return {"field": key, "old": old, "new": new}

    def _record(self, key: str, old: dict | None, new: dict | None, by: str) -> None:
        if new is None:
            self.fields.pop(key, None)
        else:
            self.fields[key] = new
        self._seq += 1
        self.log.append({"seq": self._seq, "field": key, "old": old, "new": new, "at": self._clock(), "by": by})
        if len(self.log) > MAX_LOG:
            del self.log[0 : len(self.log) - MAX_LOG]

    def replace_all(self, new: Sheet, by: str = "import") -> None:
        """Replace every field (used by import) as ONE logged step, so it can be undone."""
        old, fresh = dict(self.fields), dict(new.fields)
        self.fields = fresh
        self._seq += 1
        self.log.append({"seq": self._seq, "field": "*", "old": old, "new": fresh, "at": self._clock(), "by": by})
        if len(self.log) > MAX_LOG:
            del self.log[0 : len(self.log) - MAX_LOG]

    def undo(self) -> dict:
        if not self.log:
            raise _err("nothing to undo", E.NOTHING_TO_UNDO)
        last = self.log.pop()
        if last["field"] == "*":
            self.fields = dict(last["old"])
        elif last["old"] is None:
            self.fields.pop(last["field"], None)
        else:
            self.fields[last["field"]] = last["old"]
        return last

    # ---- reading ------------------------------------------------------------------------------------------------
    def values(self) -> dict:
        return {k: v["value"] for k, v in self.fields.items()}

    def view(self) -> dict:
        vals = self.values()
        return {
            "fields": self.fields,
            "warnings": consistency_warnings(vals),
            "missing": [k for k in CORE_FIELDS if k not in self.fields],
            "can_undo": bool(self.log),
            "log_length": len(self.log),
            "notice": (
                "Values marked AI are suggestions. Surface features only: hidden damage cannot be seen. "
                "Decision support, not an engineering approval."
            ),
        }

    # ---- export / import ----------------------------------------------------------------------------------------
    def export(self) -> dict:
        return {"format": "sheet.v1", "fields": self.fields, "edit_log": self.log}

    @staticmethod
    def from_export(blob: bytes | str | dict, clock: Callable[[], str] | None = None) -> Sheet:
        if isinstance(blob, (bytes, str)):
            if len(blob) > MAX_EXPORT_BYTES:
                raise _err("sheet file too large", E.FILE_TOO_LARGE)
            try:
                d = json.loads(blob)
            except (ValueError, RecursionError) as exc:
                raise _err("not valid JSON", E.BAD_FILE_FORMAT) from exc
        else:
            d = blob
        if not isinstance(d, dict) or d.get("format") != "sheet.v1" or not isinstance(d.get("fields"), dict):
            raise _err("not a sheet.v1 file", E.BAD_FILE_FORMAT)
        sh = Sheet(clock)
        for key, rec in d["fields"].items():
            if not isinstance(rec, dict) or set(rec) != {
                "value",
                "unit",
                "source",
                "confidence",
                "updated_by",
                "updated_at",
            }:
                raise _err(f"field '{key}' has a malformed record")
            if rec["source"] not in SOURCES:
                raise _err(f"field '{key}': bad source")
            clean = check_value(key, rec["value"], rec["unit"])
            c = rec["confidence"]
            if not _valid_confidence(c):
                raise _err(f"field '{key}': bad confidence")
            sh.fields[key] = {
                "value": clean,
                "unit": FIELDS[key].get("unit"),
                "source": rec["source"],
                "confidence": float(c),
                "updated_by": _clean_text(rec["updated_by"], "updated_by", 64),
                "updated_at": _clean_text(rec["updated_at"], "updated_at", 40),
            }
        # the edit log of an imported file is not trusted to rewrite history: a fresh, empty log starts here
        return sh
