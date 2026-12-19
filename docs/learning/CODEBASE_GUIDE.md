# Codebase Guide (for students and judge preparation)

**Status: ITERATION_001 (victim localization) is implemented and explained below. Nothing else exists yet.** This file is updated after every completed feature using `/explain-code`, and only describes code that is actually implemented and was checked against the source.

## How each feature entry must look

1. **System picture** — where the feature sits; how data moves (diagram).
2. **Module walkthrough** — purpose, inputs, outputs, key functions/classes with `path:line`, dependencies, interactions.
3. **Algorithms** — concept, why chosen, maths, implementation, assumptions, limitations, complexity (e.g. GCC-PHAT, TDOA, FoS).
4. **Worked example** — small numbers you can redo by hand.
5. **Judge preparation** — problem solved, approach, alternatives, limitations, tests that prove it, likely questions with accurate answers.

## Index

| Feature | Iteration | Entry |
|---|---|---|
| Victim localization (synthetic data → GCC-PHAT → TDOA → cloud → UI) | ITERATION_001 | [below](#iteration_001--victim-localization) |
| Part B scene model, rubble generator, editable feature sheet | ITERATION_007 | [below](#iteration_007--part-b-scene-model-rubble-generator-and-editable-feature-sheet) |

## Update rule

A feature cannot be COMPLETED until its entry exists here. Complex modules may get their own file under `docs/learning/`, linked from this index.


---

## ITERATION_001 — Victim localization

### 1. The system picture

```mermaid
flowchart LR
  UI[Browser UI<br/>frontend/src/main.ts] -->|POST /api/synth or upload| API[FastAPI<br/>src/subsurface/api/app.py]
  API --> SYN[synth.generate<br/>known ground truth]
  UI -->|POST /api/localize| API --> PIPE[pipeline.localize]
  PIPE --> QC[qc.channel_qc / geometry_quality]
  PIPE --> BP[filters.bandpass_zero_phase]
  BP --> G[gccphat.gcc_phat per pair]
  G --> C[consistency.reject_inconsistent]
  C --> T[tdoa.solve_tdoa]
  T --> R[LocalizationResult JSON]
  R --> UI
```

Data travels as a `Recording` (channels x samples + sensor positions) → pairwise delays → one 3D position with uncertainty → JSON → the 3D view. The frontend and backend talk only over loopback HTTP. The algorithm packages (`signal`, `localization`) never import FastAPI, so they can be tested alone.

### 2. Modules

| Module | Purpose | Input → output | Key symbols |
|---|---|---|---|
| `src/subsurface/localization/types.py` | Data contracts and safe loading | NPZ bytes → validated `Recording`; result dataclasses | `Recording`, `validate_recording` (L62), `load_recording_npz` (L113), `LocalizationResult` (L184) |
| `src/subsurface/localization/synth.py` | Ground-truth oracle: builds recordings from a known source | `SynthConfig` → (`Recording`, truth) | `generate` (L81), `default_sensors` (L46) |
| `src/subsurface/signal/filters.py` | Zero-phase bandpass and band power | waveform → filtered waveform | `bandpass_zero_phase` (L19), `band_power` (L30) |
| `src/subsurface/signal/qc.py` | Per-channel QC and array-geometry quality | channels / positions → flags, warnings | `channel_qc` (L10), `geometry_quality` (L51) |
| `src/subsurface/localization/gccphat.py` | Delay between two channels | two waveforms → τ, PSR, σ | `gcc_phat` (L26) |
| `src/subsurface/localization/consistency.py` | Reject pairs whose delays contradict the others | pair delays → kept pairs + reasons | `closure_scores` (L15), `reject_inconsistent` (L37) |
| `src/subsurface/localization/tdoa.py` | 3D solve, uncertainty, probability cloud | pair delays + sensor positions → position, covariance, cloud | `solve_tdoa` (L63), `credible_ellipsoid` (L151) |
| `src/subsurface/localization/pipeline.py` | Orchestration and the status model | `Recording` → `LocalizationResult` | `localize` (L63), `LocalizeConfig` (L32) |
| `src/subsurface/api/app.py` | HTTP layer, limits, security headers | JSON/NPZ → JSON | endpoints at L110–L196 |
| `frontend/src/{main,scene,api,geometry}.ts` | Operator UI and 3D view | API JSON → panels + Three.js scene | `View.show`, `toThree` |
| `scripts/eval_localization.py` | Seeded sweep for error distribution and coverage | seeds → JSON report | `run_case`, `main` |

### 3. Algorithms

**GCC-PHAT (`gccphat.py`).** *Concept:* if two sensors hear the same source, their signals are time-shifted copies; the cross-correlation peaks at the shift. *Why PHAT:* dividing the cross-spectrum by its magnitude keeps only phase, which gives a sharp peak that survives echoes. *Maths:* R_ij(τ) = IFFT{ X_i(f)·X_j*(f) / |X_i(f)·X_j*(f)| }, τ̂ = argmax R. Sign convention: τ_ij = t_i − t_j (arrival at i minus at j); tested in `test_sign_convention_tau_ij_is_ti_minus_tj`. *Implementation details that matter:* only bins inside the analysis band get weight (otherwise PHAT amplifies pure noise bins); a Tukey taper (α = 0.1) stops spectral leakage being whitened into error; zero-padding the spectrum ×8 interpolates the correlation; a parabola refines the peak. PSR (peak ÷ RMS of the correlation away from the peak) says how real the peak is. *Assumptions:* one dominant coherent source, similar waveforms at both sensors. *Limits:* fails when the signal is too weak for the record length, and the per-pair σ is a heuristic, not a Cramér-Rao bound. *Complexity:* O(N log N) per pair, 28 pairs for 8 sensors.

**TDOA triangulation (`tdoa.py`).** Each delay constrains the source to a hyperboloid: τ_ij = (|r − s_i| − |r − s_j|)/v. With v known, 3 independent delays fix r (so ≥ 4 sensors); we use all pairs and weight them by σ. Velocity is not known, so it has a Gaussian prior; a coarse grid evaluates the likelihood over (x, y, z) and several v values, and the grid maximum seeds a Gauss-Newton refinement (`scipy.optimize.least_squares`) that fits (x, y, z, v) with the prior as an extra residual. The covariance is (JᵀJ)⁻¹ from that fit, scaled by max(1, χ²/dof) and by the calibrated `cov_inflation`. The probability cloud is the grid posterior marginalised over v. *Worked example:* a 1 ms timing error at 3000 m/s is 3 m of path difference, which is why sub-sample delay accuracy matters. *Assumptions:* straight rays, homogeneous velocity, point source. *Limit:* if all sensors are in one plane, a source at (x, y, +z) and (x, y, −z) give identical delays; `geometry_quality` warns and the solver's z < 0 constraint picks the buried one.

**Consistency (`consistency.py`).** For exact delays, τ_ij + τ_jk = τ_ik. A bad pair breaks every triangle it is in, so the median closure residual per pair finds it; the worst offender is dropped and the check repeats.

### 4. Status model
`localize` never returns a bare number: `DETECTED`, `NO_DETECTION` (too few pairs reach PSR ≥ 6, or delays contradict a single point source), `INSUFFICIENT_DATA` (< 4 usable channels or connected sensors), `INVALID_INPUT` (with the stable error code). On failure `estimate_m` is `None`. `detection_confidence` is an uncalibrated heuristic score.

### 5. Judge preparation
- **What problem does it solve?** Where is a trapped source, with how much uncertainty, from multi-channel vibration data without any network.
- **Why this approach?** GCC-PHAT + TDOA is the handbook's named, physics-based method (PRD §14.1); every step is testable against exact ground truth.
- **Alternatives?** ML classifier/regressor (rejected: handbook asks for physics-valid localization); beamforming/SRP (heavier; possible later); closed-form hyperbolic solvers (fragile with noisy delays).
- **Limitations?** Only synthetic data; straight rays; known-form velocity prior; coherent generator decoys are not handled yet; credible region calibration varies by condition (66–100 % coverage for a nominal 90 %).
- **Which tests prove it?** `tests/test_gccphat.py` (known delays, sign), `tests/test_pipeline.py` (noise-free < 1 cm, noise-only not detected, sensor drop, coplanar warning, injected bad pair), `tests/test_validation.py` and `tests/test_api.py` (negative/security), `frontend/e2e/localization.spec.ts` (UI shows the API numbers, no external requests), `docs/quality/ENGINEERING_VALIDATION.md` (error distribution).
- **Likely questions.** *"How do you know the uncertainty is right?"* We measured coverage on held-out seeds: about 90 % pooled but 66 % in the hardest cell, so we label it approximate. *"Why did you pick PSR 6?"* It is a development choice: 0 false detections in 300 noise-only cases; it still needs a real decoy test. *"What if the velocity is wrong?"* The prior carries the uncertainty; with the true velocity ±10 % off (inside the prior's 1σ) the median error stayed 0.14–0.19 m versus 0.19 m unbiased; larger biases are untested. *"Is it real data?"* No, and we say so.


## ITERATION_002 — Knock detector and clutter rejection (`src/subsurface/detection/`)
**Problem.** The ITERATION_001 localizer finds *any* coherent point source. Engine noise or rain played from one place is also coherent, so it gets "localized". We need to tell a knock from clutter.
**Flow** (`analyze.py: extract`, `decide`): (1) `suppress_lines` finds narrow spectral lines common to all channels (generator harmonics) and zeroes them in the frequency domain; (2) the unchanged ITERATION_001 `localize` runs; (3) if a source was found, `beamform` delays each channel by its predicted travel time and averages (coherent gain), (4) `features.character_features` measures the beam (kurtosis, crest, frame-energy variation, event density/rate/shape, harmonic comb strength, spectral balance), (5) `detector.Detector.score` (logistic regression) gives a knock score compared with a threshold for the chosen mode; (6) the result lists each test with evidence.
**Why a beam:** at -10 dB one channel looks like noise; averaging 8 aligned channels gives about 9 dB.
**Training** (`scripts/train_detector.py`, `dataset.py`): synthetic geometry + ESC-50 audio (knock-like clips vs clutter clips and a generator comb, each as a coherent point source). Folds 1-3 train, fold 4 sets thresholds per beam-strength bin, fold 5 is only used by `scripts/eval_detection.py`.
**Judge Q&A.** *Why not a neural network?* No real through-rubble data; a 17-feature logistic regression is explainable and small. *Is 0% false alarms proven?* No: 0/150 generator decoys has a 95% upper bound of about 2.4%. *Did recall go up?* No: see ENGINEERING_VALIDATION.md; the gain is clutter rejection. *Is the score a probability?* No. *Real data?* None used.


## ITERATION_004 — Judge-readable victim position view (`frontend/src/layout.ts`, `draw.ts`, `main.ts`)

**What it does, in one breath.** After an analysis, the main area shows (1) a sentence answering "is there a candidate, where, how deep", (2) a top-down map and (3) a side view of depth. The old 3D scene is still there as a second tab. Nothing in the algorithms changed: every number is read from the `/api/analyze` (or `/api/localize`) result.

**Files (all in `frontend/`)**
- `src/layout.ts`: pure functions, unit-tested in `tests/layout.test.ts` (22 Vitest tests in total with the geometry tests).
  - `regionCov` and `ellipse2`: turn the 90% credible region (`semi_axes_m`, `axes_directions`) into the matrix C of the ellipsoid {x : x'C⁻¹x ≤ 1} and project it onto the map (east/north) or the side view (east/up). `sqrt(C[2][2])` is the depth half-extent.
  - `niceStep`, `fitBounds`, `makeProjector` (same scale on both axes, north up) and `makeProjectorStretch` (the side view may exaggerate depth up to 3x; the drawing says so).
  - `modelledArrivals`: arrival delay at each sensor if the source were at the estimate (distance / fitted speed). It colours the sensors (earliest = bright) and is labelled "+x ms". It is derived from the estimate, not a separate measurement.
  - `isDepthWeak`: depth half-extent above 1 m, or above 3x the horizontal half-extent.
  - `buildModel`, `bannerFor`, `summaryText`: build what is drawn and the wording. Wording rules (tested): always "for rescuer verification"; a negative says it "does not prove nobody is there"; never "confirmed".
- `src/draw.ts`: Canvas 2D drawing (`drawPlan`, `drawSection`). It records `data-target-px`, `data-target-m` and `data-depth-m` on the canvases so Playwright can check the drawn position against the API. Labels flip to the other side of the marker when there is no room (a pixel test caught a label hiding the marker).
- `src/main.ts`: `showAnswer`, `redrawMaps`, tab switching; errors also appear in the banner.
- `e2e/screens.spec.ts`: regenerates `docs/quality/screens/*.png` with `SCREENSHOTS=1 npm run e2e` (synthetic data only).

**Where to point judges.** Banner first, then the red target on the map ("east 13.3 m, north 2.1 m of S1"), then the side view ("estimated depth 2.0 m", orange bar = depth uncertainty). Orange text states the horizontal uncertainty in numbers when the ellipse is too small to see.

**Defend honestly.** The map shows a model estimate from synthetic-validated methods; the 90% region is calibrated on synthetic data only. The side view is not to scale when it says so. The flat-array and 6-sensor cases have much larger depth uncertainty and the warning line appears.

**Amendment 2026-12-18 (review fixes).** The sensor labels "S4 +4.35 ms" are *modelled* arrival times (distance from the estimate divided by the fitted speed), not measured delays; the UI says so, and shows none when the fitted speed is missing. `draw.ts` now has `placeBlock` (pure) which places the candidate text so it never covers the marker, a sensor or a sensor label; `MIN_FONT_PX` keeps text at 12 px or more; grid loops are capped at 60 lines. `text.ts` holds the tested `esc` function. `main.ts` clears both drawings on any error (`clearMaps`). New tests: `tests/draw.test.ts` (mock canvas) and an extended `tests/layout.test.ts`.


## ITERATION_007 — Part B scene model, rubble generator and editable feature sheet

**What it does, in one breath.** Part B needs something to analyse. This iteration defines what a rubble scene *is* (convex solid pieces with a material and a mass), generates six reproducible simulated scenes whose "critical pieces" are known by construction, and lets a soldier fill in or correct what they see (cracks, tilt, material ...) with every value tagged manual, AI or edited. It does **not** judge stability yet: that is ITERATION_008.

**Files**
- `src/subsurface/structure/scene.py`
  - `Element.from_dict` (line 79) / `Element.build`: checks one piece; a convex hull (`scipy.spatial.ConvexHull`) gives volume, so `mass = density × volume`; a piece whose points are not all hull corners is refused as non-convex.
  - `_hull_centroid` (137): volume centroid by summing tetrahedra.
  - `_overlap_radius` (159): a linear programme finds the largest ball inside two pieces at once; above 1 cm it means interpenetration. `_touching` (167) asks whether the pieces, each grown by 2 cm, share a point (a contact).
  - `Scene.from_dict` (192), `validate` (259): strict checks (finite numbers, caps, ids, ground, overlaps, cavity free, victim not inside a piece) and non-fatal warnings (a piece with no chain of contacts to the ground).
  - `near_pairs` (297) filters piece pairs by bounding box first and refuses scenes with more than 20 000 near pairs (time cap); `contacts` (309) is cached; `supported_ids` (325) follows contacts down to the ground.
  - `content_hash` (248): sha256 of the scene rounded to 6 decimals, so the same scene gives the same hash.
- `src/subsurface/structure/generator.py`: `generate(case, seed)` (256) with one builder per case (`_arch` 111, `_lintel` 148, `_lean_to` 164, `_pancake` 188, `_random_pile` 210, `_staged` 224). `rest_model_falls` (45) is an independent, deliberately simple "does it fall" rule (centre of mass over the support polygon of what remains, cascading) used to write the truth for the flat cases; it shares no code with the future solver.
- `src/subsurface/structure/features.py`: `FIELDS` (the field list with units and ranges), `check_value` (96), `consistency_warnings` (130, rules R1-R7), `Sheet.set` (188; manual change of an AI value becomes `edited`; an AI value cannot overwrite a person's), `undo` (246), `export`/`from_export` (275/279, re-validates every record, size cap, fresh log).
- `src/subsurface/api/structure.py`: routes under `/api/structure` (cases, schema, scene, get, sheet patch/undo/export/import). Scene creation runs behind a 2-slot semaphore (`BUSY` if both are taken) and results are kept in a 16-entry in-memory store.
- Frontend: `src/structure.ts` (pure helpers: `hull2d`, `sideOutlines`, `fieldEditPayload`, `confidenceBand`), `src/structureui.ts` (the "Structure (Part B)" tab: side view drawing, sheet form, undo/export/import), `src/main.ts` (three-way tab switch).

**Worked example (redo by hand).** A 2 × 1 × 1 m concrete box: volume 2 m³, mass 2 × 2400 = 4800 kg (test `test_box_volume_mass_and_centroid_match_hand_calculation`). Lintel case: if the left column goes, the lintel's centre of mass (x = 0) is no longer over the remaining support (the right column, at x = half the span, 1.3 to 1.7 m), so the rest model says it falls: column critical, lintel not.

**Defend honestly.**
- Truth is correct by construction under simplifications (rigid blocks, centre-of-mass rule, low-friction mechanism argument for arch and lean-to). It is a *best case*, not a field result.
- Scenes are simulated. Pieces are convex, so real broken rubble is only approximated.
- AI values do not exist yet (ITERATION_010 adds the CNN); the `ai` source and `PROTECTED_VALUE` rule are built and tested ahead of it.
- Consistency warnings are plain rules written by us, not engineering code limits. They warn; the soldier decides.
- Likely question: "How do you know the keystone is the keystone?" Answer: here by design; ITERATION_008 will compute it with a limit-equilibrium solver and compare it with this designated truth, and we will say where they disagree.

**After review (2026-12-18).** Scene validation runs once and is cached, with a 20 s budget (`_tick`, `VALIDATE_BUDGET_S`); `truth` in an uploaded scene is refused (`allow_truth=False`), so only generated cases show a designated truth; sheet import is one undoable step (`Sheet.replace_all`); huge integers and unhashable JSON values give typed errors; "busy" is HTTP 503. `edited` means a person changed an AI value or an already-edited value; a first entry stays `manual`.

**Tests.** `tests/test_structure_scene.py` (46), `tests/test_structure_sheet.py` (60), `frontend/tests/structure.test.ts` (11 Vitest), `frontend/e2e/structure.spec.ts` (6 Playwright).

## ITERATION_008 — Stability engine, keystone map, removal ranking
**In one breath.** Treat each piece of rubble as a rigid solid block resting on others by friction only. For a given friction, a linear programme asks "can every block's weight be balanced by contact forces that push but never pull and stay inside the friction cone?". If not, the unbalanced blocks fall, we drop them and ask again. A **keystone** is a piece whose removal makes other pieces fall by 5 cm or more (or by an amount we cannot bound). We repeat this for every piece, over many friction values (Monte Carlo), and rank pieces from lowest to highest risk to remove.
**Where.** `src/subsurface/structure/equilibrium.py` (`build_contacts` finds contact patches and picks the flattest separating plane; `EquilibriumModel` builds the LP columns `n + mu*d_k` with 8 friction directions; `standing_set` drops and repairs; `margin` is the largest sideways load held), `removal.py` (`Analyzer.removal`, `movement_potential`, `analyze`, `whatif`), `damage.py` (sheet value to friction factor table, unreviewed), API `src/subsurface/api/structure.py` (`/analyze`, `/whatif`), UI `frontend/src/structureui.ts`.
**Judge questions.** *Is it validated?* Against closed-form cases (flat block min(mu, b/h), incline tan(theta) = mu) yes; against the generator's designated truth F1 = 1.0 but that is circular, and against real rubble not at all. *Why no cohesion?* Conservative for loose rubble; D-018. *Where does the damage table come from?* Our assumptions; unreviewed by an engineer; the UI says so. *What is the weakest point?* Contacts are grown by 2 cm so thin overhangs read slightly too stable (QA-041); big scenes are slow (QA-044).
**Tests.** `tests/test_structure_equilibrium.py`, `tests/test_structure_removal.py`, API tests in `tests/test_structure_sheet.py`, Vitest and Playwright structure specs.

## ITERATION_009 — Cavity map and route ranking
**In one breath.** Slice the void into 10 cm cubes (a voxel grid). A cube is walkable if it has a floor, 0.5 m of headroom and 0.6 m of width across the direction of travel. A* (a shortest-path search that uses a never-too-large guess of the remaining distance) runs from the victim outward to any open entry, with extra cost near elements that the keystone analysis marks as likely keystones. Routes found one after another are penalised so the next one differs. Each route gets a score (exposure, clearance, length, can a casualty be backed out) and a plain reason.
**Where.** `src/subsurface/structure/routes.py`: `build_grid`, `derive`/`walkable`, `astar`, `exposure_field`, `_line_of_sight`, `find_routes`; endpoint in `src/subsurface/api/structure.py`; plan view `drawPlan` in `frontend/src/structureui.ts`.
**Judge questions.** *Is the map from photos?* No: from the scene model; photo mapping is not claimed. *Is the best route safe?* No: "lower risk", and only if it stays 0.4 m from every flagged element. *Why 0.6 m?* An assumption for a crawling rescuer, adjustable. *What if there is no way?* The answer "no route" or "no lower-risk route" is shown. *Weakness:* width is measured in whole voxels (QA-050); no digging through blocks.

## ITERATION_011 — Shoring and Factor of Safety
**In one breath.** Pick a slab or lintel; the code works out which way it spans (where it is held up), cuts a 1 m strip, and treats it as a beam in OpenSeesPy (a structural analysis library). Load = its own weight, what sits on it, a 200 kg person at the worst spot, plus a sideways aftershock push. Factor of Safety = what the beam can take / what it must take, for the weakest check (bending, shear, prop, bearing). If it is below 2, it tries props one at a time where they help most. Props are put in tight after the weight is already on, so they only help against the later loads.
**Where.** `src/subsurface/structure/shoring.py`: `beam_from_element`, `solve_beam` (two-stage OpenSees run), `evaluate`, `shore`; endpoint in `api/structure.py`; button and pins in `frontend/src/structureui.ts`.
**Judge questions.** *Is 2.0 reached?* It is measured per scene, not assumed; on our generated reinforced slabs it is already far above 2, shoring only matters for light long beams. *Where do the strengths come from?* Our assumptions, unreviewed. *Do you check the walls?* Only bearing; wall stability, connections and ground are not checked, and the output says "Beam only". *Why 1 m strip?* So a 200 kg person is not averaged over a wide slab. *Weakness:* greedy search is not proven optimal.

## ITERATION_013 — Commander screen, EVAL_REPORT and demo
**In one breath.** A new "Commander" tab runs the Part B pipeline in stages on one screen: scene, a quick keystone map (20 runs, badge PRELIMINARY), routes, the Factor of Safety of the first slab, then a refined map (200 runs, badge REFINED). Each line carries its evidence (share of runs, route exposure, sensitivity range). `EVAL_REPORT.md` is not typed: `scripts/eval_part_b.py` writes `docs/quality/eval_partb.json` (keystone TP/FP/FN/TN and F1, shoring table, timings) and `scripts/make_eval_report.py` turns that plus the two Part A result files into the report; tests re-read every number.
**Where.** `frontend/src/commander.ts` (staging, stale-run guard `runId`), `frontend/src/structure.ts` (`removalRows`, `routeRows`, `stageBadge`), `src/subsurface/evalreport.py`, `src/subsurface/limitations.py` (shared with the UI through `/api/structure/limitations`), `docs/development/DEMO_SCRIPT.md`, `frontend/e2e/demo.spec.ts`.
**Judge questions.** *Is F1 = 1.0 real?* It is agreement with the generator's own truth, which shares the solver's simplifications; independent validation is listed as not measured. *Is fast mode faster?* No: analysis time barely depends on the run count (measured); it is staged so the first answer appears early. *Where do the report numbers come from?* Result JSON files, hashed in the report; a test fails if the report differs from them. *Why does shoring show no change for generated scenes?* They are strong reinforced slabs; only constructed light beams need props.

## ITERATION_010 — Photo to suggested sheet values
**In one breath.** In the Structure tab you pick a photo. The browser shrinks it to 480 px on the long side, cuts it into 32 x 32 tiles and sends the pixels. The server checks the photo is usable (not dark, not blurry), scores every tile with a small CNN (3 convolution layers, run in plain NumPy), and applies one rule per defect: "present" if at least K tiles are confident. Present defects become suggestions tagged AI with a confidence; everything else says "ask the soldier". You click accept to write one into the sheet (it never overwrites something a person typed).
**Why the confidence is a measured number.** Tile probabilities were too optimistic for whole photos. We scored held-out photos once and show the measured precision of the rule (spalling 0.76, rebar 0.80, corrosion 0.78) as the confidence.
**What it refuses to do.** Cracks (not detected), absence ("not seen" is not "none"), material (the model was only trained on simulated patches and mislabelled real concrete as steel 25% of the time).
**Where.** `src/subsurface/perception/` (`model.py` NumPy CNN and checksummed weights, `render.py` simulated patches, `quality.py` gate, `calibration.py`, `service.py` the rule and mapping), `/api/structure/{sid}/perceive`, `frontend/src/photo.ts`, training in `scripts/train_perception.py`, data in `scripts/extract_codebrim.py`, whole-photo evaluation in `scripts/eval_perception_images.py`, results in `docs/quality/eval_perception*.json` and EVAL_REPORT.md section 5b.
**Judge questions.** *Does it work on real structures?* Only on concrete-bridge photos (CODEBRIM) so far, at about three correct out of four reports for spalling, rebar and corrosion; not on collapsed buildings. *Why not detect cracks?* Cracks are thin lines; a 32-pixel tile of a downsized photo loses them (tile recall 0.01). *Is the dataset in the repo?* No: non-commercial licence; scripts rebuild it. *Why NumPy at inference?* The server needs no ML library and the weight file is plain arrays with a checksum.

## ITERATION_014 — The photo with the evidence drawn on it
**In one breath.** When you read a photo, the browser also tells the server which cells of the photo's 32-pixel grid it sent (`grid_cols`, `grid_rows`, `tile_ids`). The server answers as before plus an `overlay`: for spalling, rebar and corrosion, the tiles at or above 0.70 (row, column, tile probability), but only for classes whose whole-photo rule fired and whose suggestion passed your minimum. The browser keeps the scaled photo on one canvas and draws the tiles on a second, transparent canvas above it.
**Tile id to pixels.** `id = row * cols + col`; the rectangle is `(col*32, row*32, 32, 32)` on the scaled photo (`tileRect` in `frontend/src/overlay.ts`). `hitTest` goes the other way (mouse position, divided by the canvas display scale, to an id); the strip at the right and bottom that is not a whole tile is never analysed, so it hits nothing.
**Three different numbers.** *Tile probability* is one tile's model output (the tooltip). *Photo-level precision* (0.76, 0.80, 0.78) is how often a suggestion for the whole photo was right (the legend and the suggestion list). *Overlay reliability* (0.74, 0.81, 0.69) is how often a drawn tile overlaps an annotated defect of that class (shown under the picture). They answer different questions and are never mixed.
**What is deliberately not drawn.** Cracks (not detected), isolated hits when the rule did not fire (measured overlap only 0.15 to 0.24), any photo with fewer than 75 or more than 192 tiles, and anything from an unusable photo. An undrawn tile does not mean undamaged: only about a quarter to a third of annotated tiles are drawn.
**Where.** `service.py` (`stride_ids`, `validate_grid`, `build_overlay`, `OVERLAY_PRECISION`), `api/structure.py` (`PerceiveRequest`), `frontend/src/overlay.ts` (geometry, styles, drawing), `structureui.ts` (`renderOverlay`, `wireOverlay`), `scripts/eval_overlay_precision.py`, `docs/quality/eval_overlay.json`.
**Judge questions.** *Why is the legend precision different from the tooltip number?* See "Three different numbers". *Why are the colours also patterns?* So the classes stay distinguishable without colour. *Is the photo uploaded?* No, only 32 x 32 tiles; the photo stays in the browser tab and is dropped when a new structure is made.

## ITERATION_015 — Risk and time for each route
**In one breath.** For every route to the victim the program now gives two numbers. *Risk* (0 to 1, lower is better) is the old route score with the length part removed: exposure to likely keystones, how tight the passage is, and whether a rescuer could back out. *Time* is how long it would take to get to the victim: each step of the path is walked upright, crawled or squeezed depending on the local width and headroom, each with an assumed speed, plus a fixed 30 s allowance at the entry. The server then marks the route with the lowest risk, the one with the lowest time, and which routes no other route beats on both numbers (a Pareto front: "not beaten").
**Where.** `src/subsurface/structure/routes.py`: `risk_from_terms`, `step_regime`, `merge_speeds`, `estimate_time`, `annotate_tradeoff` (pure functions, tested on hand-built inputs), constants `SPEED_*`, `UPRIGHT_*`, `SQUEEZE_MARGIN_M`, `ENTRY_SETUP_S`; `find_routes(..., speeds=None)` calls them after the unchanged search. Request field `speeds_m_s` in `src/subsurface/api/structure.py`. Constructed test scenes in `src/subsurface/structure/constructed.py`. Frontend: `frontend/src/tradeoff.ts` (formatting, badges, chart geometry, no DOM except `drawChart`), `frontend/src/commander.ts` (`renderTradeoff`, `drawTradeoff`), table and panels in `frontend/index.html`.
**Key choices.** (1) The combined score and `rank` are untouched (a golden file from the old code proves it); risk and time are additive fields. (2) Ties are decided on the *reported* numbers (risk to 2 decimals, time to 0.5 min), so two routes that show the same time can never be called fastest and slower. (3) If every route ties on an axis there is no label for it. (4) The server writes the labels and the sentence; the browser only shows them (so there is one place to test). (5) Every server string is shown as text, and label strings go through a fixed whitelist.
**Judge questions.** *Is the safest route safe?* No: it only has the lowest estimated risk among the routes found, and if it still passes near a keystone the row says so. *Where do the speeds come from?* They are our assumptions (0.6, 0.3, 0.1 m/s), labelled as such on screen and in every answer; the model range (+/-30%) shows how much the numbers move. *Why do all times look equal on the staged cavity?* The routes are about 2 m long in a wide, tall corridor, so walking takes seconds against a 30 s allowance, rounded to 0.5 min; the report states this tie rate instead of tuning it away. *Is the fastest route the fastest possible?* No: the search minimises exposure-weighted length, not time, so a better route on either axis may exist that was not found.
**Tests.** `tests/test_route_tradeoff.py` (hand-computed risk and time, regime boundaries, Pareto cases, golden regression, hostile `speeds_m_s`), `tests/test_route_tradeoff_report.py`, `frontend/tests/tradeoff.test.ts`, `frontend/e2e/tradeoff.spec.ts`; validation `scripts/eval_route_tradeoff.py` -> `docs/quality/ROUTE_TRADEOFF_REPORT.md`.
