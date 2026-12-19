---
iteration: 014
title: Photo overlay: show on the picture which tiles each suggestion comes from
status: IMPLEMENTING
created: 2026-12-19
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_010 (merged to main), ITERATION_007
---

# ITERATION_014 - Show where on the photo each suggestion comes from (Part B)

## 1. Feature objective
A rescuer uploads a photo in the Structure tab and sees that same photo with coloured, patterned, labelled highlights on the tiles that led to each "suggested" spalling, exposed-rebar or corrosion value. Clicking a suggestion row highlights its tiles. Hovering or tapping a tile shows its class and tile probability. When nothing is suggested, the photo is shown with no highlights and the reason. The overlay always says "unshaded does not mean undamaged; the model misses most defects". It is decision support, not a safety assessment.

## 2. Existing project context
- Browser decode and tiling: `frontend/src/photo.ts`. `scaledSize` scales the long side to 480 px. `tilePatches` cuts non-overlapping 32x32 tiles, row-major, evenly strided to at most 192 with `t = floor(k * total / take)`, and returns only `{n, bytes}`. It does not return which grid cells were kept.
- Browser flow: `frontend/src/structureui.ts` (the `st-photo-run` handler and `renderPerceived`). `frontend/src/api.ts` has `structPerceive`, which posts to `/api/structure/{sid}/perceive`.
- Server: `src/subsurface/perception/service.py` has `decode_patches`, `presence` (the whole-photo rule), `perceive`, `PRESENCE_MIN_TILES`, `PHOTO_PRECISION`, `PHOTO_PRECISION_CI95`, `TILE_THRESHOLD = 0.70`, `MIN_MEASURED_TILES = 75`, `MAX_MEASURED_TILES = 192`. `src/subsurface/api/structure.py` has `PerceiveRequest` (`extra="forbid"`, strict types), `perceive_photo` and the `_perceive_slot` semaphore of 2. Today's response has suggestions and observations only. It has no per-tile data.
- Model and eval: `src/subsurface/perception/model.py` (`DEFECTS`, `PATCH`, `Perceiver.predict`), `quality.py`, `calibration.py`. `scripts/extract_codebrim.py` has `parse_boxes`, `TAGS`, the 70/15/15 `split_of`, and `tiles_for` (a tile gets a box class when the box covers at least 50% of the tile). `scripts/eval_perception_images.py` has `photo_tiles(iid)` and `collect`; it selects tiles with `np.linspace(...).astype(int)`, not the browser's `floor(k * stride)`. Recorded results: `docs/quality/eval_perception.json`, `docs/quality/eval_perception_images.json`.
- Tests to extend: `tests/test_perception.py` (fixed-model fixture `_fixed`, `_textured`, `_b64`), `frontend/tests/structure.test.ts`, `frontend/e2e/structure.spec.ts`.
- Decisions and status: `docs/development/DECISIONS.md` (D-025 to D-027), `Project_Status.md`, `TEST_REPORT.md`, `SECURITY_AUDIT.md`, `CODEBASE_GUIDE.md`.
- Measured facts this iteration must not contradict (from the 010 evaluation): tile recall on held-out CODEBRIM bridge photos is only 0.36 to 0.48 for spalling, rebar and corrosion and 0.01 for cracks; on one real demo photo with spalling and rebar annotated the model found neither; tile precision at 0.70 is about 0.83 (spalling), 0.86 (rebar), 0.78 (corrosion); photo-level precision is 0.76, 0.80, 0.78 (95% intervals 0.65 to 0.84, 0.67 to 0.89, 0.69 to 0.85); nothing is validated on collapsed buildings.
- Overlay of detections on the picture: none yet. ITERATION_010 recorded "boxes on the photo" as a deviation (a list with accept buttons instead).

## 3. Functional requirements
FR-1 **Tile geometry from the browser.** `tilePatches` also returns `{cols, rows, ids}`. `ids` is the strictly increasing list of row-major grid indices actually sent; `cols` and `rows` are the full grid size. The request sends `grid_cols`, `grid_rows` and `tile_ids`.

FR-2 **Server validation.** The three new fields are optional, but all three or none. With none, behaviour is exactly as in ITERATION_010 and `overlay` is `null`. With all three: `grid_cols` and `grid_rows` are strict integers from 1 to 15; `len(tile_ids) == n_patches`; every id is a strict integer (not a bool) in `[0, cols*rows)`, strictly increasing (so unique and sorted); `n_patches == min(cols*rows, 192)`. Any violation gives a typed 422 error and nothing is scored. The server does not require the exact stride formula (that would couple it to browser floating-point behaviour).

FR-3 **Per-tile output.** The response gains an `overlay` object (section 8). It covers only spalling, exposed_rebar and corrosion_stain. Each class lists only tiles with calibrated probability at or above `TILE_THRESHOLD` (0.70), the fixed tile threshold and not the user's precision threshold. A listed tile is `{id, row, col, p}`, `p` rounded to 3 decimals, taken from the same `Perceiver.predict` output the whole-photo rule uses.

FR-4 **What is shaded.** A class is `shown: true` only when the photo is usable, the tile count is in range (75 to 192), the whole-photo rule fired for the class, and its suggestion status is `suggested` (so the user's precision threshold is respected). Otherwise `shown: false` with a plain-language `reason` and `tiles: []`; `n_hits` still reports the count of tiles at or above 0.70. Decision: when the photo rule did not fire, individual tiles at or above 0.70 are not drawn, not even faintly. Isolated tile hits are what the photo-level rule exists to discount, and showing them would mark where the model is least reliable. The text says "N tiles reached 0.70 but fewer than K are needed; not shown".

FR-5 **Cracks and efflorescence** are never drawn and never returned per tile. There is no toggle in this slice (Q1).

FR-6 **Overlay canvas.** In the Structure tab, below the photo controls, a `<figure>` holds a base canvas (the scaled photo, kept in browser memory only) and a transparent overlay canvas. Shaded tiles are drawn with an Okabe-Ito colour per class (spalling vermillion `#D55E00`, exposed rebar blue `#0072B2`, corrosion orange-yellow `#E69F00`), a distinct pattern per class (diagonal hatch, cross-hatch, dots) and a distinct outline (solid, dashed, dotted), so classes are distinguishable without colour. A legend shows the same swatch, pattern, outline and label for each class. The label is the field name plus the whole-photo measured precision with its 95% interval, for example "spalling (photo-level precision 0.76, 95% 0.65 to 0.84)". The legend never shows a tile probability as a confidence.

FR-7 **Tile inspection.** Hover, tap or keyboard focus on a shaded tile shows a tooltip (`textContent` only), for example "Tile row 3, column 5: spalling tile probability 0.82 (this one tile; not the photo-level precision)". A tile with several classes lists all of them.

FR-8 **Row to tiles.** Clicking a suggestion row (and Enter or Space on it) highlights only that class's tiles and dims the others. Clicking it again, or pressing Escape, clears the highlight. Rows with status `ask_the_soldier` have no tiles and say so.

FR-9 **Honest caveat, always visible with the overlay.** Exact text: "Unshaded does not mean undamaged. On held-out bridge photos the model missed most defects (tile recall 0.36 to 0.48), and it is not validated on collapsed buildings. Cracks are not detected from photos." Also shown is "Overlay reliability" with the new measured number and n (FR-12); if not yet measured it says "not yet measured". It is never invented.

FR-10 **Unusable, out-of-range or no-rule-fired photos.** The photo is still displayed with no highlights, and a status line gives the server's reason (not usable, outside 75 to 192 tiles, or "no defect passed the whole-photo rule"). The caveat still shows.

FR-11 **Accessible equivalent.** Next to the canvas is a text list, grouped by class, of every shaded tile ("spalling: row 3, column 5, tile probability 0.82"). Each item is a focusable `<button>` (Tab order). Focusing or activating it highlights the tile on the canvas. The canvas has `role="img"` and an `aria-label` summarising counts per class. The list and the canvas are driven by the same data.

FR-12 **Measurement.** `scripts/eval_overlay_precision.py` reports, on the held-out CODEBRIM test split, the tile-level overlay precision: the share of tiles that would be shaded (FR-4 logic) that overlap an annotated box of the same class (section 7). The result goes to `docs/quality/eval_overlay.json` and `TEST_REPORT.md`, and the UI reads the reliability numbers from constants pinned to that file by a test (same pattern as `test_measured_precision_constants_equal_the_recorded_whole_photo_evaluation`).

FR-13 **Lifecycle.** The photo bitmap and overlay state are dropped when a new structure is loaded, a new photo is run, or the structure changes. The photo is never uploaded (only patches are, as in 010), never written to disk, and not stored in the sheet export.

FR-14 The existing flow is unchanged: suggestions only, "accept as AI value" buttons, nothing written to the sheet by `/perceive`.

## 4. Non-functional requirements
- **Offline.** No CDN, no external fonts or images, no network call except `/api/...` on the same origin. Patterns are drawn with canvas code, not image assets.
- **Performance targets** (targets until measured): server per-tile payload for at most 192 tiles under 20 KB; overlay redraw for 192 tiles under 50 ms on a laptop browser; tooltip hit-test O(1); no added server time beyond rounding and serialising existing model output (no second forward pass).
- **Determinism.** The same patches and ids give an identical `overlay` (probabilities rounded to 3 decimals, tiles ordered by id). The measurement script is seeded (bootstrap with a fixed seed) and deterministic to rounding.
- **No tuning.** `TILE_THRESHOLD`, `PRESENCE_MIN_TILES` and the model are untouched. The test split is scored once.
- **Size limits.** The request cap in `PerceiveRequest` still bounds `patches_b64`. `tile_ids` is capped at 192 items.

## 5. Architectural constraints
- Python 3.13, FastAPI, pydantic strict types, `extra="forbid"`. Inference stays pure NumPy, no image library on the server.
- Frontend is TypeScript with Vite. The overlay is plain canvas 2D and needs no new dependency.
- Overlay geometry is a pure module (`frontend/src/overlay.ts`) with no DOM access, so it is unit-testable. DOM code stays in `structureui.ts`.
- Per-tile selection logic stays in `service.py`. Rules and constants are not duplicated in TypeScript.
- No changes to `src/subsurface/localization/` or `signal/`.
- Existing `/perceive` tests keep passing unchanged; the new fields are additive and optional.
- Record one decision in `DECISIONS.md` (next free D-number): which tiles are shaded, why weak hits and cracks are not shown, and the stated meaning of the tile probability.

## 6. Affected files and modules
- `src/subsurface/perception/service.py`: `validate_tile_ids`, `build_overlay`, `OVERLAY_CLASSES`, overlay reliability constants.
- `src/subsurface/api/structure.py`: `PerceiveRequest` optional fields; `perceive_photo` passes them through.
- `frontend/src/photo.ts`: `tilePatches` returns the grid; `Perceived` type gains `overlay`.
- `frontend/src/overlay.ts` (new): pure geometry, hit-test, legend model.
- `frontend/src/structureui.ts`, `frontend/index.html`, stylesheet: figure, canvases, legend, list, tooltip. `frontend/src/api.ts`: request type.
- `scripts/eval_overlay_precision.py` (new), `docs/quality/eval_overlay.json` (generated).
- Tests: `tests/test_overlay.py` (or in `tests/test_perception.py`), `frontend/tests/overlay.test.ts` (new), `frontend/tests/structure.test.ts`, `frontend/e2e/overlay.spec.ts` (or `structure.spec.ts`).
- Docs: `CODEBASE_GUIDE.md`, `TEST_REPORT.md`, `Project_Status.md`, `DECISIONS.md`, `DEMO_SCRIPT.md`, `SECURITY_AUDIT.md` (by the auditor only).

## 7. Implementation approach
**Order matters.** Start with the measurement (step 1), because the numbers shown in the UI come from it.
1. **Measurement script.** For each test-split CODEBRIM photo (via `extract_codebrim.split_of`), build tiles as `eval_perception_images.photo_tiles` does, also recording each kept tile's `(row, col)`. Run `model.predict` and the existing `S.presence` per class. Shade tiles with probability at least 0.70 for photos where the rule fires and the tile count is in range. A shaded tile is correct if an annotated box of the same class covers at least 50% of the tile (same definition as `tiles_for`, same `X.parse_boxes`, boxes scaled by `k`). Also report a lenient variant (any overlap) and overlay recall (share of annotated tiles that are shaded). Report per class: n shaded tiles, n photos contributing, overlay precision, and a 95% interval that resamples whole photos (seeded bootstrap, because tiles in a photo are correlated). Also report the same quantity for tiles at or above 0.70 in photos where the rule did not fire (the "weak hits" we do not show), to justify that decision with a number. The tuning split may be used to dry-run the script; the test split is scored once and written verbatim, including if poor. State plainly that CODEBRIM boxes are coarse. The browser strides with `floor(k * total / take)` and the eval used `linspace(...).astype(int)`: share the stride rule with a fixture test (`(total, take, expected ids)` cases checked in Python and Vitest). If the rules differ for any CODEBRIM-sized grid, align the eval to the browser rule or report the difference. Do not retune.
2. **Server.** `validate_tile_ids(ids, cols, rows, n)` (typed errors) and `build_overlay(pd, ids, cols, status_by_field, usable, in_range)`, reusing the arrays `perceive` already computes (no second model call). `perceive(...)` accepts optional `grid`. `overlay` is `null` when no grid was sent.
3. **Frontend geometry.** `overlay.ts`: `tileRect(id, cols, scale)` returns pixel rectangles in the scaled-photo frame (origin top-left, y down, 32 px per tile), `displayRect` for CSS scaling, `hitTest(x, y, cols, rows, scale)` returns an id or null (the unanalysed edge strip is null), `legendModel`.
4. **UI.** `renderPerceived` also calls `renderOverlay(sid, r)`: draws the retained scaled-photo canvas, the overlay canvas and the legend, fills the text list from `r.overlay`, wires row click, hover or tap, focus and Escape. All text through `textContent` or `esc`. Inert placeholder before any photo.
5. **Demo.** Add a section to `docs/development/DEMO_SCRIPT.md`: upload a prepared photo, show the shaded tiles and legend, click a row, hover a tile, then upload a blurred or dark photo and show "no highlights, and why". Use a fixed-model response or a generated image (a real CODEBRIM photo only if licensing allows it in the repository).

## 8. Data contracts and interfaces
**Request** `POST /api/structure/{sid}/perceive`: existing fields unchanged, plus
```
grid_cols: int 1..15 (optional)
grid_rows: int 1..15 (optional)
tile_ids:  list[int], length == n_patches, strictly increasing, each in [0, grid_cols*grid_rows) (optional)
```
All three or none. id = row * grid_cols + col; origin is the top-left tile; tiles are 32 x 32 px in the scaled photo (long side at most 480).

**Response** gains:
```
overlay: null | {
  tile_px: 32, grid_cols, grid_rows, n_examined, n_grid_cells,
  tile_threshold: 0.70,
  caveat: "<FR-9 text>",
  classes: [ { class: "spalling"|"exposed_rebar"|"corrosion_stain",
               field: "spalling"|"exposed_rebar"|"corrosion",
               shown: bool, reason: str, n_hits: int,
               photo_precision: float, photo_precision_ci95: [lo, hi],
               overlay_precision: null | {value, ci95: [lo, hi], n_tiles, n_photos},
               tiles: [ {id, row, col, p} ] } ]
}
```
`tiles` is empty unless `shown`. `p` is the calibrated tile probability to 3 decimals. `overlay_precision` comes from pinned constants (null until measured). Cracks and efflorescence never appear. The server does not receive or echo pixel-space image dimensions; the browser owns them. Browser frame: scaled photo pixels, top-left origin, y down; canvas CSS scaling is uniform and hit-testing converts CSS pixels to scaled-photo pixels. Errors use the existing typed error body (`code`, `message`).

## 9. Error-handling requirements
- Bad grid fields give a typed 4xx with a clear message. Partial grid fields are rejected. Nothing is scored on a bad request.
- Booleans, floats, strings, NaN, negatives, duplicates, unsorted ids, huge lists and out-of-grid ids are rejected without leaking exceptions or stack traces.
- The existing 503 "busy" behaviour is unchanged.
- If the browser cannot draw, the text list and suggestions still appear with a visible message that the picture overlay is unavailable.
- If `overlay` is `null` (older server or no grid), the UI shows the photo with "overlay not available" and 010 behaviour unchanged.
- Very small or very large photos keep the existing client errors (too small, over 100 MP).
- A stale response (another structure loaded or another photo run meanwhile) is ignored, using the existing `current?.structure_id === sid` guard plus a run counter.

## 10. Security requirements
- Treat `tile_ids`, grid sizes and the photo as untrusted. All validation is server-side at the boundary (strict pydantic types plus explicit checks); client checks are convenience only.
- Render every server string (class names, reasons, notes, tooltip text) with `textContent` or `esc`. No `innerHTML` with unescaped server data.
- No new network destinations, no CDN, no `eval`, no inline event handlers built from data. The photo bitmap is never uploaded, persisted or logged.
- The tile list and response size are bounded (at most 3 x 192 entries).
- The photo may show people: the UI note says the photo stays in the browser; it is not stored in the sheet or the export.
- An independent `security-auditor` review is required before COMPLETED; findings go to `SECURITY_AUDIT.md`.
- No dataset images, annotation files or secrets are committed. `eval_overlay.json` holds aggregate numbers only (and CODEBRIM image numbers).

## 11. Test cases
**Unit, server**
- `validate_tile_ids` accepts a correct strided set and rejects every hostile case: negative id, id equal to cols*rows, duplicate, unsorted, wrong length, `True`/`False`, float, string, None entries, 10^9, a 5,000-element list; grid 0, 16 and negative; `n_patches != min(cols*rows, 192)`; partial grid fields.
- Per-tile equality: with the fixed model fixture and a fixed `_textured(...)` input, each listed `p` equals `round(model.predict(...)["defects"][i, j], 3)`; listed tiles are exactly those with `p >= 0.70`, sorted by id.
- Hand-computed small fixture: a 5x4 grid with ids 0..19, three known hit tiles, expected `row`/`col` (id 7 gives row 1, col 2 in a 5-col grid).
- Rule gating: below K hits gives `shown: false` with `n_hits` set and `tiles` empty; a suggestion below the user's threshold gives `shown: false`; out-of-range tile counts (74 and 193, the latter via `build_overlay` directly) and unusable photos return no tiles with reasons.
- Cracks and efflorescence never appear even at probability 0.99.
- Omitted grid gives `overlay: null` and a response otherwise identical to 010 (regression). Determinism: two identical calls give equal JSON.

**Unit, frontend (Vitest, `overlay.test.ts`)**
- `tileRect` and `hitTest` for landscape (480x320, 15x10), portrait (320x480, 10x15), square, an extreme strip (480x32, 15x1) and non-multiple-of-32 sizes (edge strip returns null): exact pixel rectangles, `hitTest(centre of tileRect(id)) == id` for every id, corners and boundary pixels between tiles.
- Strided case: a 15x15 grid (225 tiles) strided to 192, where `tilePatches` ids equal the shared fixture list, are strictly increasing and in range, and the ids map to the rectangles of the pixels actually copied (synthetic RGBA image with a unique colour per tile).
- CSS scaling: a canvas displayed at 0.5x and 2x still hits the right tile.
- Legend model: three classes have distinct colour, pattern and outline strings. Label building escapes: a class or reason such as `<img onerror=...>` appears as literal text.

**Integration**
- Real endpoint with the fixed model (`_fixed` helper and TestClient): response contains `overlay`, the sheet is not modified, bad grid returns the typed error, the busy semaphore still returns 503.

**End-to-end (Playwright, offline)**
- Check how `frontend/e2e/structure.spec.ts` starts the backend and follow it. If the real model cannot be forced to fire on a generated photo, intercept `/perceive` with a response saved from the fixed-model integration test (`tests/fixtures/`) and say so in the test name and in `TEST_REPORT.md` (it tests the UI contract, not the model).
- Upload a generated photo: highlights appear on the expected tiles (overlay canvas pixel colour at a known tile centre and at an unshaded tile), the legend lists the three classes, the caveat is visible.
- Clicking a suggestion row dims the other classes; Escape clears it. Hover over a shaded tile shows "tile probability" and not "precision". Keyboard: Tab reaches the list buttons and the focused one highlights its tile.
- No external requests: every recorded URL is same-origin.
- Unusable (dark or blurred), out-of-range and rule-not-fired photos: the photo is shown, no pixels are shaded, the reason text is visible.
- XSS: a mocked response with `<script>` or `<img onerror>` in the reason, class label or note does not execute and appears as text.

**Negative and performance**
- Hostile requests via the real API (above). A malformed response (missing `overlay.classes`, wrong types) does not crash the UI.
- Redraw time for 192 tiles under 50 ms and payload under 20 KB, measured and recorded (targets until measured).

**Engineering validation with ground truth**
- `eval_overlay_precision.py` on the held-out CODEBRIM test split: tile-level overlay precision per class with n tiles, n photos and a photo-clustered 95% interval, the lenient variant, overlay recall and the weak-hit precision. A test pins that the UI constants equal the recorded JSON.
- A synthetic check with exact labels: a rendered image where a known box is the only defect region; the shaded tiles lie inside the box (simulated-patch renderer, labelled as simulated, not a real-photo claim).
- State what was not validated: collapsed buildings, photos not at normal distance, annotation coarseness.

## 12. Acceptance criteria
1. With the fixed model and a valid grid, `/perceive` returns `overlay` whose listed tiles equal the model output at or above 0.70 for shown classes, exactly (3-decimal rounding only).
2. Every hostile `tile_ids` or grid case in section 11 returns a typed error. No case returns 500 or partial output.
3. For the tested aspect ratios (landscape, portrait, square, strip, strided 225 to 192 tiles), 100% of tile ids map to the correct pixel rectangle and hit-test back to their id.
4. In the Playwright run: highlights appear for a fired class, row click isolates its tiles, the tooltip shows tile probability and never labels it precision, 0 non-same-origin requests, and 0 shaded pixels when unusable, out of range or rule not fired, with the reason shown.
5. The caveat text is present whenever a photo is displayed. Cracks and efflorescence are never drawn. Classes are distinguishable by pattern and outline in a greyscale screenshot check.
6. The text list equals the shaded tiles one to one and all items are keyboard reachable. Injected markup renders as text.
7. `docs/quality/eval_overlay.json` exists with per-class n tiles, n photos, overlay precision, interval, lenient variant, overlay recall and weak-hit precision, from the test split scored once. The UI shows these numbers and not hand-typed ones; if poor, the UI shows them as they are.
8. All earlier tests pass (backend, Vitest, Playwright). Lint and type checks pass. Offline run verified. `security-auditor` and QA passes done with no open Critical or High findings. Docs updated.

## 13. Documentation requirements
- `CODEBASE_GUIDE.md`, written from the real source: the tile-id contract, `build_overlay`, `overlay.ts`, how a tile id becomes a pixel rectangle, why weak hits and cracks are not shown, and the difference between tile probability, photo-level precision and overlay precision.
- `TEST_REPORT.md`: new tests and results, the measurement table with n and intervals, the mocked-versus-real note for the Playwright test, performance numbers actually measured, what was not verified.
- `Project_Status.md`: ITERATION_014 entry with branch, state, honest limits. `DECISIONS.md`: the overlay decision. `DEMO_SCRIPT.md`: overlay demo steps.
- Move the prompt through `drafts/` to `approved/` to `completed/` per `CLAUDE.md`, with append-only dated amendments.

## 14. Explicit out-of-scope items
- New model training, retraining or recalibration; changes to `TILE_THRESHOLD`, `PRESENCE_MIN_TILES`, `PHOTO_PRECISION` or the whole-photo rule.
- Crack detection, and showing cracks or efflorescence (including an "unconfirmed observations" toggle).
- Drawing boxes at original resolution, segmentation, sub-tile localisation.
- Severity or area changes, material filling, any "none" or "safe" statement.
- Changes to the sheet, accept flow or stability engine; hardware.
- Storing, exporting or uploading the photo. Validation on collapsed buildings.

---

## Assumptions
- A1: Optional `grid_cols`, `grid_rows`, `tile_ids` are sent by the browser (tile positions come from the browser) and validated server-side; the server checks consistency and bounds only, not the stride formula.
- A2: Only tiles at or above 0.70 for spalling, rebar and corrosion are shaded, and only when the photo is usable, in range, the rule fired and the suggestion status is `suggested`. A user threshold above the measured precision therefore also removes the shading.
- A3: Weak hits (tiles at or above 0.70 where the rule did not fire) are not drawn, not even faintly; only their count is shown, and the measurement quantifies their precision to justify this.
- A4: No toggle for cracks and efflorescence in this slice: no whole-photo rule or measured photo-level precision for them, and cracks have tile recall 0.01.
- A5: Tooltips show tile probability, explicitly labelled as one tile's value. The legend shows the whole-photo measured precision. The overlay reliability number comes from the new measurement.
- A6: Overlap means at least 50% tile coverage by a same-class annotated box (the existing extraction rule). Intervals resample whole photos.
- A7: Okabe-Ito colours plus hatch, cross-hatch and dot patterns plus solid, dashed and dotted outlines; the exact palette is the implementer's choice if the distinguishability test passes.
- A8: Unanalysed grid cells (striding and edge strips) are not drawn but are counted in the caveat.
- A9: `eval_perception_images.photo_tiles` selection may differ from the browser's; the implementer checks and reports this.
- A10: The Playwright test may need a mocked `/perceive` if the real model cannot be made to fire on a generated photo. How `frontend/e2e/structure.spec.ts` starts the backend was not verified in drafting.

## Blocking questions (defaults apply if unanswered)
1. Should cracks and efflorescence get an optional "unconfirmed observations" toggle, off by default? Default: no (A4).
2. Should weak hits (isolated tiles at or above 0.70 where no rule fired) ever be shown, for example faintly? Default: no (A3).
3. May a real CODEBRIM photo be used in the demo and in the e2e test? Default: no, generated images only, because the redistribution licence is unchecked.

## Change log
- 2026-12-19: DRAFT created by `/feature` (prompt-engineer agent); status set to REVIEW. Not approved; nothing implemented.
- 2026-12-19: APPROVED by the developer (exact command APPROVE ITERATION_014); moved to approved/, status IMPLEMENTING. Open questions take their stated defaults.
