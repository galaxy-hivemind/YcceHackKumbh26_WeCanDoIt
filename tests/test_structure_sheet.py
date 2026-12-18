"""ITERATION_007: feature sheet rules, provenance, undo, export/import and the API."""

import json

import pytest
from fastapi.testclient import TestClient

from subsurface import errors as E
from subsurface.api.app import app
from subsurface.structure.features import FIELDS, Sheet, check_value, consistency_warnings


def _sheet():
    n = iter(range(10_000))
    return Sheet(clock=lambda: f"2026-12-18T00:{next(n) // 60:02d}:{next(n) % 60:02d}+00:00")


def _code(fn, *a, **k):
    with pytest.raises(E.InputValidationError) as ei:
        fn(*a, **k)
    return ei.value.code


@pytest.mark.parametrize(
    "key,val",
    [
        ("tilt_deg", 0),
        ("tilt_deg", 90),
        ("tilt_direction_deg", 360),
        ("crack_width_mm", 50),
        ("wall_displacement_mm", 2000),
        ("exposed_rebar", True),
        ("material", "timber"),
    ],
)
def test_boundary_values_accepted(key, val):
    check_value(key, val)


@pytest.mark.parametrize(
    "key,val",
    [
        ("tilt_deg", -0.1),
        ("tilt_deg", 90.1),
        ("tilt_direction_deg", 361),
        ("crack_width_mm", 50.01),
        ("wall_displacement_mm", 2001),
        ("beam_displacement_mm", -1),
        ("material", "wood"),
        ("exposed_rebar", "yes"),
        ("tilt_deg", True),
        ("tilt_deg", "5"),
        ("tilt_deg", float("nan")),
        ("tilt_deg", float("inf")),
        ("spalling", "extreme"),
    ],
)
def test_out_of_range_or_wrong_type_rejected(key, val):
    assert _code(check_value, key, val) == E.BAD_FIELD_VALUE


def test_unknown_field_and_wrong_unit():
    assert _code(check_value, "colour", 1) == E.UNKNOWN_FIELD
    assert _code(check_value, "crack_width_mm", 3, "cm") == E.BAD_FIELD_VALUE
    assert _code(check_value, "material", "steel", "mm") == E.BAD_FIELD_VALUE


def test_every_numeric_field_has_unit_and_sane_range():
    for k, d in FIELDS.items():
        if d["kind"] == "number":
            assert d["unit"] and d["min"] < d["max"], k


# ---- consistency rules: each must fire on its trigger and stay silent otherwise ----------------------------------
RULES = {
    "R1": (
        {"crack_pattern": "diagonal_shear", "crack_width_mm": 12.0, "wall_displacement_mm": 0.0},
        {"crack_pattern": "diagonal_shear", "crack_width_mm": 12.0, "wall_displacement_mm": 8.0},
    ),
    "R2": ({"material": "timber", "exposed_rebar": True}, {"material": "timber", "exposed_rebar": False}),
    "R3": ({"crack_pattern": "none", "crack_width_mm": 2.0}, {"crack_pattern": "none", "crack_width_mm": 0.0}),
    "R4": ({"crack_pattern": "map", "crack_width_mm": 0.0}, {"crack_pattern": "map", "crack_width_mm": 1.0}),
    "R5": ({"material": "steel", "spalling": "severe"}, {"material": "steel", "spalling": "none"}),
    "R6": ({"tilt_deg": 12.0}, {"tilt_deg": 12.0, "tilt_direction_deg": 90.0}),
    "R7": ({"trend": "growing"}, {"trend": "growing", "crack_pattern": "diagonal_shear", "crack_width_mm": 3.0}),
}


@pytest.mark.parametrize("rid", RULES)
def test_rule_fires_and_clears(rid):
    bad, ok = RULES[rid]
    assert rid in [w["id"] for w in consistency_warnings(bad)]
    assert rid not in [w["id"] for w in consistency_warnings(ok)]


def test_r1_does_not_fire_below_five_mm():
    v = {"crack_pattern": "diagonal_shear", "crack_width_mm": 4.9, "wall_displacement_mm": 0.0}
    assert "R1" not in [w["id"] for w in consistency_warnings(v)]


def test_warnings_never_block_or_rewrite_values():
    sh = _sheet()
    sh.set("crack_pattern", "diagonal_shear")
    sh.set("crack_width_mm", 12)
    sh.set("wall_displacement_mm", 0)
    assert [w["id"] for w in sh.view()["warnings"]] == ["R1"]
    assert sh.values() == {"crack_pattern": "diagonal_shear", "crack_width_mm": 12.0, "wall_displacement_mm": 0.0}


# ---- provenance ---------------------------------------------------------------------------------------------------
def test_ai_value_overwritten_by_person_becomes_edited_and_undo_restores_ai():
    sh = _sheet()
    sh.set("material", "concrete", source="ai", confidence=0.7)
    assert sh.fields["material"]["source"] == "ai"
    sh.set("material", "masonry")
    f = sh.fields["material"]
    assert (f["value"], f["source"]) == ("masonry", "edited")
    sh.undo()
    assert (sh.fields["material"]["value"], sh.fields["material"]["source"]) == ("concrete", "ai")


def test_ai_cannot_overwrite_a_person_entered_value():
    sh = _sheet()
    sh.set("material", "masonry")
    assert _code(sh.set, "material", "concrete", source="ai", confidence=0.9) == E.PROTECTED_VALUE
    assert sh.fields["material"]["value"] == "masonry"


def test_ai_needs_confidence_and_confidence_is_bounded():
    sh = _sheet()
    assert _code(sh.set, "material", "steel", source="ai") == E.BAD_FIELD_VALUE
    for c in (-0.1, 1.1, float("nan"), True):
        assert _code(sh.set, "material", "steel", confidence=c) == E.BAD_FIELD_VALUE


def test_clear_field_and_undo_chain():
    sh = _sheet()
    sh.set("tilt_deg", 5)
    sh.set("tilt_deg", None)
    assert "tilt_deg" not in sh.fields
    sh.undo()
    assert sh.fields["tilt_deg"]["value"] == 5
    sh.undo()
    assert "tilt_deg" not in sh.fields
    assert _code(sh.undo) == E.NOTHING_TO_UNDO


def test_log_is_capped():
    sh = _sheet()
    for i in range(1100):
        sh.set("tilt_deg", i % 90)
    assert len(sh.log) == 1000


def test_updated_by_is_bounded_text():
    sh = _sheet()
    assert _code(sh.set, "tilt_deg", 1, updated_by="x" * 65) == E.BAD_FIELD_VALUE
    assert _code(sh.set, "tilt_deg", 1, updated_by="a\x00b") == E.BAD_FIELD_VALUE


# ---- export / import ----------------------------------------------------------------------------------------------
def test_export_import_round_trip():
    sh = _sheet()
    sh.set("material", "concrete", source="ai", confidence=0.6)
    sh.set("crack_width_mm", 3, unit="mm")
    again = Sheet.from_export(json.dumps(sh.export()))
    assert again.fields == sh.fields and again.log == []


@pytest.mark.parametrize(
    "blob",
    [b"{not json", b"[]", b'{"format":"sheet.v2","fields":{}}', b'{"format":"sheet.v1","fields":[]}', b"[" * 100000],
)
def test_import_rejects_malformed(blob):
    assert _code(Sheet.from_export, blob) in (E.BAD_FILE_FORMAT, E.BAD_FIELD_VALUE)


def test_import_rejects_oversize_and_bad_records():
    assert _code(Sheet.from_export, b" " * (300 * 1024)) == E.FILE_TOO_LARGE
    rec = {"value": 999, "unit": "deg", "source": "manual", "confidence": 1, "updated_by": "x", "updated_at": "t"}
    assert _code(Sheet.from_export, {"format": "sheet.v1", "fields": {"tilt_deg": rec}}) == E.BAD_FIELD_VALUE
    rec = {**rec, "value": 5, "source": "robot"}
    assert _code(Sheet.from_export, {"format": "sheet.v1", "fields": {"tilt_deg": rec}}) == E.BAD_FIELD_VALUE
    assert _code(Sheet.from_export, {"format": "sheet.v1", "fields": {"tilt_deg": {"value": 1}}}) == E.BAD_FIELD_VALUE


# ---- API ----------------------------------------------------------------------------------------------------------
@pytest.fixture()
def client():
    return TestClient(app, base_url="http://127.0.0.1:8765", headers={"host": "127.0.0.1:8765"})


def test_api_scene_and_sheet_flow(client):
    r = client.post("/api/structure/scene", json={"case": "staged_cavity", "seed": 1})
    assert r.status_code == 200
    body = r.json()
    sid = body["structure_id"]
    assert body["scene"]["summary"]["n_elements"] == 8 and body["truth"]["critical"]
    assert "decision support" in body["notice"].lower()
    r = client.patch(f"/api/structure/{sid}/sheet", json={"field": "crack_pattern", "value": "diagonal_shear"})
    assert r.json()["fields"]["crack_pattern"]["source"] == "manual"
    client.patch(f"/api/structure/{sid}/sheet", json={"field": "crack_width_mm", "value": 12, "unit": "mm"})
    r = client.patch(f"/api/structure/{sid}/sheet", json={"field": "wall_displacement_mm", "value": 0})
    assert [w["id"] for w in r.json()["warnings"]] == ["R1"]
    assert client.post(f"/api/structure/{sid}/sheet/undo").json()["fields"].get("wall_displacement_mm") is None
    exp = client.get(f"/api/structure/{sid}/sheet/export").json()
    assert (
        client.post(f"/api/structure/{sid}/sheet/import", json={"sheet": exp}).json()["fields"].keys()
        == exp["fields"].keys()
    )
    assert client.get(f"/api/structure/{sid}").json()["sheet"]["fields"].keys() == exp["fields"].keys()


def test_api_ai_then_person_edit_marks_edited(client):
    sid = client.post("/api/structure/scene", json={"case": "random_pile", "seed": 0}).json()["structure_id"]
    client.patch(
        f"/api/structure/{sid}/sheet",
        json={"field": "material", "value": "concrete", "source": "ai", "confidence": 0.8},
    )
    r = client.patch(f"/api/structure/{sid}/sheet", json={"field": "material", "value": "masonry"})
    assert r.json()["fields"]["material"]["source"] == "edited"


def test_api_errors_are_typed_and_leak_nothing(client):
    r = client.post("/api/structure/scene", json={"case": "nope"})
    assert r.status_code == 422 and r.json()["code"] == E.UNKNOWN_CASE
    assert client.post("/api/structure/scene", json={}).status_code == 422
    assert client.post("/api/structure/scene", json={"case": "random_pile", "scene": {}}).status_code == 422
    assert client.get("/api/structure/" + "0" * 32).status_code == 404
    assert client.get("/api/structure/../../etc/passwd").status_code in (404, 405)
    sid = client.post("/api/structure/scene", json={"case": "random_pile"}).json()["structure_id"]
    r = client.patch(f"/api/structure/{sid}/sheet", json={"field": "tilt_deg", "value": 500})
    assert r.status_code == 422 and r.json()["code"] == E.BAD_FIELD_VALUE
    assert client.post(f"/api/structure/{sid}/sheet/undo").status_code == 422  # nothing to undo yet
    r = client.post("/api/structure/scene", json={"scene": {"elements": [{"id": "a", "vertices": "x"}]}})
    assert r.status_code == 422 and "Traceback" not in r.text


def test_api_custom_scene_and_oversize_body(client):
    ok = {
        "scene": {
            "name": "mine",
            "ground_z": 0,
            "elements": [
                {
                    "id": "a",
                    "kind": "block",
                    "material": "concrete",
                    "vertices": [[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)],
                }
            ],
        }
    }
    r = client.post("/api/structure/scene", json=ok)
    assert r.status_code == 200 and r.json()["truth"] is None
    r = client.post(
        "/api/structure/scene", content=b"x" * (3 * 1024 * 1024), headers={"content-type": "application/json"}
    )
    assert r.status_code == 413


def test_api_store_is_bounded(client):
    ids = [
        client.post("/api/structure/scene", json={"case": "random_pile", "seed": i}).json()["structure_id"]
        for i in range(20)
    ]
    assert (
        client.get(f"/api/structure/{ids[0]}").status_code == 404
        and client.get(f"/api/structure/{ids[-1]}").status_code == 200
    )


def test_api_cross_origin_patch_refused(client):
    sid = client.post("/api/structure/scene", json={"case": "random_pile"}).json()["structure_id"]
    r = client.patch(
        f"/api/structure/{sid}/sheet", json={"field": "tilt_deg", "value": 1}, headers={"origin": "http://evil.example"}
    )
    assert r.status_code in (400, 403)
