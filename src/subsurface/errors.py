"""Typed errors shared by the algorithm packages and the API.

Every invalid-input class has its own stable ``code`` so tests, the API and the UI can
distinguish failures without parsing messages.
"""

from __future__ import annotations


class SubSurfaceError(Exception):
    """Base class. ``code`` is stable; ``message`` is safe to show to an operator."""

    code = "ERROR"

    def __init__(self, message: str, *, code: str | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class InputValidationError(SubSurfaceError):
    code = "INVALID_INPUT"


# Stable codes for the validation failures required by ITERATION_001.
TOO_FEW_CHANNELS = "TOO_FEW_CHANNELS"
BAD_SAMPLE_RATE = "BAD_SAMPLE_RATE"
NON_FINITE_DATA = "NON_FINITE_DATA"
SHAPE_MISMATCH = "SHAPE_MISMATCH"
DUPLICATE_SENSORS = "DUPLICATE_SENSORS"
DEGENERATE_GEOMETRY = "DEGENERATE_GEOMETRY"
BAD_SENSOR_POSITION = "BAD_SENSOR_POSITION"
FILE_TOO_LARGE = "FILE_TOO_LARGE"
BAD_FILE_FORMAT = "BAD_FILE_FORMAT"
MISSING_FIELD = "MISSING_FIELD"
BAD_PARAMETER = "BAD_PARAMETER"

GRID_TOO_LARGE = "GRID_TOO_LARGE"
NUMERIC_RANGE = "NUMERIC_RANGE"
BUSY = "BUSY"
BANK_MISSING = "BANK_MISSING"  # ESC-50 clip bank not built (QA-017)
MODEL_MISSING = "MODEL_MISSING"  # perception model not trained (ITERATION_010)
BAD_IMAGE = "BAD_IMAGE"

# ITERATION_007 (Part B scene model and feature sheet)
BAD_SCENE = "BAD_SCENE"
SCENE_TOO_LARGE = "SCENE_TOO_LARGE"
UNKNOWN_CASE = "UNKNOWN_CASE"
UNKNOWN_FIELD = "UNKNOWN_FIELD"
BAD_FIELD_VALUE = "BAD_FIELD_VALUE"
NOTHING_TO_UNDO = "NOTHING_TO_UNDO"
PROTECTED_VALUE = "PROTECTED_VALUE"
ANALYSIS_TIMEOUT = "ANALYSIS_TIMEOUT"
GRID_TOO_LARGE = "GRID_TOO_LARGE"
