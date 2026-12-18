"""Negative tests: each malformed-input class must give its own stable code and never crash."""

import io
import zipfile

import numpy as np
import pytest

from subsurface import errors as E
from subsurface.localization.synth import SynthConfig, generate
from subsurface.localization.types import (
    Recording,
    Sensor,
    load_recording_npz,
    recording_to_npz_bytes,
    validate_recording,
)


@pytest.fixture
def good():
    rec, _ = generate(SynthConfig(seed=1, duration_s=0.5))
    return rec


def _expect(code, fn):
    with pytest.raises(E.InputValidationError) as ei:
        fn()
    assert ei.value.code == code


def test_valid_roundtrip_is_bit_exact(good):
    back = load_recording_npz(recording_to_npz_bytes(good))
    assert np.array_equal(back.data, good.data)
    assert back.fs_hz == good.fs_hz
    assert back.positions().tolist() == good.positions().tolist()
    assert back.content_hash() == good.content_hash()


def test_too_few_channels(good):
    r = Recording(good.fs_hz, good.sensors[:3], good.data[:3])
    _expect(E.TOO_FEW_CHANNELS, lambda: validate_recording(r))


@pytest.mark.parametrize("bad", [0.0, -5.0, float("nan"), float("inf")])
def test_bad_sample_rate(good, bad):
    _expect(E.BAD_SAMPLE_RATE, lambda: validate_recording(Recording(bad, good.sensors, good.data)))


@pytest.mark.parametrize("val", [np.nan, np.inf, -np.inf])
def test_non_finite_data(good, val):
    d = good.data.copy()
    d[2, 10] = val
    _expect(E.NON_FINITE_DATA, lambda: validate_recording(Recording(good.fs_hz, good.sensors, d)))


def test_sensor_count_mismatch(good):
    _expect(E.SHAPE_MISMATCH, lambda: validate_recording(Recording(good.fs_hz, good.sensors[:-1], good.data)))


def test_one_dimensional_data(good):
    _expect(E.SHAPE_MISMATCH, lambda: validate_recording(Recording(good.fs_hz, good.sensors, good.data[0])))


def test_duplicate_ids_and_positions(good):
    s = list(good.sensors)
    s[1] = Sensor(id=s[0].id, position_m=s[1].position_m)
    _expect(E.DUPLICATE_SENSORS, lambda: validate_recording(Recording(good.fs_hz, s, good.data)))
    s = list(good.sensors)
    s[1] = Sensor(id="X", position_m=s[0].position_m)
    _expect(E.DUPLICATE_SENSORS, lambda: validate_recording(Recording(good.fs_hz, s, good.data)))


def test_non_finite_sensor_position(good):
    s = list(good.sensors)
    s[0] = Sensor(id="S1", position_m=(float("nan"), 0.0, 0.0))
    _expect(E.BAD_SENSOR_POSITION, lambda: validate_recording(Recording(good.fs_hz, s, good.data)))


def test_truncated_and_garbage_files(good):
    blob = recording_to_npz_bytes(good)
    _expect(E.BAD_FILE_FORMAT, lambda: load_recording_npz(blob[: len(blob) // 2]))
    _expect(E.BAD_FILE_FORMAT, lambda: load_recording_npz(b"not an npz at all"))
    _expect(E.BAD_FILE_FORMAT, lambda: load_recording_npz(b""))


def test_pickle_payload_is_rejected_not_executed():
    buf = io.BytesIO()
    np.savez(buf, data=np.array([object()], dtype=object), fs=np.float64(1000), sensor_positions=np.zeros((4, 3)))
    _expect(E.BAD_FILE_FORMAT, lambda: load_recording_npz(buf.getvalue()))


def test_missing_field(good):
    buf = io.BytesIO()
    np.savez(buf, data=good.data, fs=np.float64(good.fs_hz))
    _expect(E.MISSING_FIELD, lambda: load_recording_npz(buf.getvalue()))


def test_oversize_file_and_zip_bomb():
    _expect(E.FILE_TOO_LARGE, lambda: load_recording_npz(b"\0" * (33 * 1024 * 1024)))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.npy", b"\0" * (70 * 1024 * 1024))  # tiny compressed, huge uncompressed
    assert len(buf.getvalue()) < 1024 * 1024
    _expect(E.FILE_TOO_LARGE, lambda: load_recording_npz(buf.getvalue()))
