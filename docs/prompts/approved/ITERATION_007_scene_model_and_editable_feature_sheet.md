---
iteration: 007
title: Part B scene model, synthetic rubble generator and editable feature sheet
status: VERIFYING
created: 2026-12-18
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_004 (UI shell)
---

# ITERATION_007 - Describe the rubble: scene model, generator and editable feature sheet (Part B)

## 1. Problem
Part B has no input model. A rescuer needs to describe what is in front of them (material, edges, tilt, cracks, wall and beam displacement, debris pattern), see what the system inferred, and correct it. We also need rubble scenes with **known truth** to test everything later, because no labelled real rubble is available.

## 2. Objective
A validated scene format, a deterministic synthetic rubble generator, and a feature sheet where every value carries its **source** (manual, AI, edited), a **confidence**, a range check and a consistency check.

## 3. Functional requirements
FR-1 **Scene model** (`src/subsurface/structure/scene.py`): elements = blocks (convex polyhedra from vertices, mass from material density), beams, slabs, columns; contacts; ground plane; a **void/cavity** volume; optional victim position (from Part A or typed). Units SI, z up, same frame as Part A. Strict validation (finite numbers, size caps: at most 500 elements, positions within +/-100 m, convexity check, no interpenetration beyond a tolerance), typed errors.
FR-2 **Synthetic generator** (`generator.py`, seeded, deterministic) producing named case types: `arch_with_keystone`, `lintel_on_two_columns`, `lean_to_slab`, `pancake_stack`, `random_pile`. Each stores its **designated truth** (which elements are keystones by construction) for later tests. A `staged_cavity` case is the demo scene.
FR-3 **Feature sheet** (`features.py`): fields for material (concrete, reinforced concrete, brick/masonry, steel, timber, mixed), edge condition, tilt (degrees, with a reference direction), crack width (mm) and pattern (none, hairline, diagonal/shear, vertical, map), wall displacement (mm), beam displacement/deflection (mm), debris pattern (stacked, scattered, leaning, pancaked, interlocked), spalling, exposed rebar, corrosion, wetness/flood, heat/fire, connection state, void type, and **trend** (growing, stable, unknown). Each value has `{value, unit, source, confidence 0..1, updated_by, updated_at}`.
FR-4 **Validation**: range checks per field (e.g. tilt 0-90 deg, crack 0-50 mm), unit checks, and **consistency warnings** (e.g. 'wall displacement 0 mm but crack pattern shear and width 12 mm', 'material timber with exposed rebar'). Contradictions never silently overwrite: the user decides.
FR-5 **Edit log**: every manual change is recorded with the old value, so a soldier can undo; the sheet can be exported/imported as JSON (size-capped, no pickle).
FR-6 **API**: `POST /api/structure/scene` (generate a case or upload a scene JSON), `GET`/`PATCH` the sheet, typed errors, no external calls.
FR-7 **UI**: a new 'Structure' tab: scene summary, the sheet as a form with source badges (AI / manual / edited) and confidence bars, warnings list, and a plain statement: 'Values marked AI are suggestions. Surface features only: hidden damage cannot be seen.'
FR-8 **Docs**: `CODEBASE_GUIDE.md` section; schema file `docs/architecture/STRUCTURE_SCHEMA.md`.

## 4. Out of scope
Stability maths (008), routes (009), CNN (010). Real-site validation; certifying anything for life-safety use; hardware or live drones; changes to `src/subsurface/localization/` and `signal/` (Part A) except reading its result.

## 5. Tests
Generator determinism (same seed, same scene hash); each case type satisfies its geometric invariants (no overlaps, contacts exist, designated keystone is present); validation rejects NaN/inf, oversized, non-convex, overlapping scenes; every range and consistency rule has a passing and a failing case; edit log restores the original; malformed JSON and oversized uploads give typed errors; UI escapes every user string; Playwright: edit a value, see the source badge change, see a consistency warning; offline run.

## 6. Acceptance criteria
1. All five generator cases produce valid scenes and store designated truth.
2. Every sheet field enforces its range; each consistency rule fires on its example and not on a clean example.
3. A manual edit is tagged `edited`, logged and undoable.
4. ruff, typecheck, build and all earlier tests pass; independent security and QA passes done; offline run done.

## 7. Questions for the developers (defaults if unanswered)
- Q1: Field list: add or drop anything? Default: as in FR-3.
- Q2: Languages: English only? Default: yes.
- Q3: Decision-support only: every screen says so, uses 'lower risk' never 'safe', and shows that results come from simulated rubble.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_007`.
- 2026-12-18: developer typed `APPROVE ITERATION_007` (hook confirmed the exact phrase); file re-read from disk, unchanged since commit 498149b; moved to approved/. Defaults used for Q1-Q3: field list as in FR-3, English only, decision-support wording.
- 2026-12-18 (amendment): implemented. Differences from the draft: six generator cases (adds `staged_cavity` for the demo); `truth` is refused in uploaded scene files (SEC-041); sheet import is one undoable step; validation has a 20 s budget; busy returns 503. Status VERIFYING: independent security and QA reviews done, fixes applied, not independently re-reviewed.
