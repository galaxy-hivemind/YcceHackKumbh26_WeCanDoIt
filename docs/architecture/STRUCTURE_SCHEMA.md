# Structure schema (Part B, ITERATION_007)

Decision support only. Scenes in this repository are **simulated or entered by hand**; nothing here is an engineering approval or a safety assessment.

## Frame and units
Same frame as Part A: x east, y north, z up, metres; the site ground surface is z = 0 and a collapsed basement lies at z < 0. `ground_z` is the height of the supporting ground of the scene.

## Scene JSON (`POST /api/structure/scene` with `{"scene": ...}`, or a `.json` file in the UI)
| Field | Rule |
|---|---|
| `name` | 1-80 printable characters (default `scene`) |
| `ground_z` | finite, within ±100 m |
| `elements` | 1 to 500 objects (more is refused with `SCENE_TOO_LARGE`) |
| `elements[].id` | 1-64 characters `A-Z a-z 0-9 _ . -`, unique |
| `elements[].kind` | `block` `beam` `slab` `column` |
| `elements[].material` | `concrete` 2400, `reinforced_concrete` 2500, `masonry` 1900, `steel` 7850, `timber` 600, `mixed` 2100 (kg/m³, handbook values used for mass = density × volume) |
| `elements[].vertices` | 4-64 points `[x, y, z]`, finite, within ±100 m, no duplicates; the shape must be a convex polyhedron (every point a corner of its convex hull), volume ≥ 1e-6 m³, extent ≤ 50 m |
| `cavity` (optional) | `{min:[x,y,z], max:[x,y,z]}` axis-aligned box, min < max; must not overlap any element |
| `victim_m` (optional) | `[x,y,z]`; must not be inside an element (warning if outside the cavity) |
| `truth`, `case`, `seed` | present on generated test scenes only; `truth` ids must exist |
Unknown keys are refused. Elements may touch but not interpenetrate (largest ball inside the intersection > 1 cm is refused). Elements more than 2 cm below `ground_z` are refused. An element with no contact chain to the ground gives a **warning**, not an error.

## Feature sheet (`PATCH /api/structure/{id}/sheet`)
Each field value is `{value, unit, source, confidence, updated_by, updated_at}`.
- `source`: `manual` (typed by a person), `ai` (a suggestion; needs a confidence), `edited` (a person changed an AI or earlier edited value).
- An AI suggestion **cannot** overwrite a value a person entered (`PROTECTED_VALUE`).
- Units are fixed per field; a different unit is refused.

| Field | Type / range |
|---|---|
| `material` | enum (as above) |
| `edge_condition` | sharp, chipped, rounded, broken, unknown |
| `tilt_deg` | 0-90 |
| `tilt_direction_deg` | 0-360 (0 = north, clockwise) |
| `crack_width_mm` | 0-50 |
| `crack_pattern` | none, hairline, diagonal_shear, vertical, map |
| `wall_displacement_mm`, `beam_displacement_mm` | 0-2000 |
| `debris_pattern` | stacked, scattered, leaning, pancaked, interlocked |
| `spalling` | none, minor, severe |
| `exposed_rebar` | true / false |
| `corrosion` | none, light, heavy |
| `wetness` | dry, damp, wet, flooded |
| `heat_fire` | none, heat_exposed, burned |
| `connection_state` | intact, damaged, failed, unknown |
| `void_type` | lean_to, pancake, v_shape, cantilever, other, unknown |
| `trend` | growing, stable, unknown |

### Consistency warnings (never block, never change a value)
R1 shear/vertical/map crack ≥ 5 mm with wall displacement 0 · R2 timber with exposed rebar · R3 pattern `none` with width > 0 · R4 shear/vertical/map pattern with width 0 · R5 steel with spalling · R6 tilt without direction · R7 trend `growing` with no crack or displacement entered.

## Edit log, export, import
Up to 1000 entries `{seq, field, old, new, at, by}`; undo restores the previous record. Export is `{"format":"sheet.v1","fields":...,"edit_log":...}`. Import accepts only `sheet.v1`, every record is re-validated, files over 256 KiB are refused, and the imported file's log is **not** trusted (a fresh empty log starts).

## Designated truth of generated cases
`truth.critical` lists elements whose removal leaves another element unsupported; `truth.non_critical` the rest. Flat resting cases (`lintel_on_two_columns`, `pancake_stack`, `staged_cavity`) use an independent rest model in `generator.py` (centre of mass inside the support polygon, cascading). `arch_with_keystone` and `lean_to_slab` use a written mechanism argument (assumes low friction). Truth is correct **by construction under these simplifications**; agreement of the later stability solver with it is a best case, not a field result.

## Errors
HTTP 422 `{code, message}`: `BAD_SCENE`, `SCENE_TOO_LARGE`, `UNKNOWN_CASE`, `UNKNOWN_FIELD`, `BAD_FIELD_VALUE`, `PROTECTED_VALUE`, `NOTHING_TO_UNDO`, `BUSY`, plus the shared `BAD_FILE_FORMAT`, `FILE_TOO_LARGE`, `BAD_PARAMETER`. Unknown or malformed structure id: 404 `NOT_FOUND`. Structure bodies are capped at 2 MiB; at most 16 structures are held in memory.
