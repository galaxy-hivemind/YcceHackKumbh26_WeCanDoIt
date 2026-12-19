# Test Report

Newest first. Each entry: date, commit, commands, results, failures (never omitted), environment.

## 2026-12-18 — ITERATION_001 (branch `feat/victim-localization`, uncommitted at time of writing)

Environment: macOS arm64, Python 3.13.9, NumPy 2.5.5, SciPy 1.18.1, Node 26, Chromium headless shell 161 (SwiftShader WebGL).

| Command | Result |
|---|---|
| `uv run pytest` | 115 passed incl. 4 slow regression-guard tests (synthetic generator, GCC-PHAT, consistency, TDOA, pipeline, negative inputs, API, offline guard, 24 security-hardening regressions), 1 deprecation warning from Starlette's TestClient |
| `uv run ruff check .` | All checks passed |
| `npm --prefix frontend run typecheck` / `test` | clean / 4 passed (Vitest) |
| `npm --prefix frontend run e2e` | 5 passed (Playwright, non-loopback requests aborted and recorded: 0) |
| `python3 scripts/validate_workflow.py` | 0 failures |
| `scripts/eval_localization.py` (held-out) | see ENGINEERING_VALIDATION.md; single analysis takes about 0.25-0.3 s on this laptop when run alone |

QA agent pass (independent): re-ran all suites, same results; mutation checks 4 of 7 caught (survivors: z<0 refinement bound, PSR gate, min_pairs); docs numbers matched the raw JSON. Gaps are QA-001..009 in BUG_TRACKER.md; QA-001..007 then got tests (103 pytest, 5 e2e) and the 3 surviving mutations plus a causal-filter mutation are now caught (scratch-copy check by me, not by the QA agent). Not measured: peak memory; behaviour on the other developer's machine; the offline test blocks the browser's non-loopback requests and Python socket connects to non-loopback addresses, but does not prove no other process-level network use; no real (non-synthetic) data was tested. mypy was not run.
Failures during development (kept for honesty): a GCC-PHAT test initially failed with 0.33-sample error (diagnosed and fixed, see ENGINEERING_VALIDATION.md); an e2e canvas check failed until `preserveDrawingBuffer` was enabled; an evaluation script bug (noise-only rows mixed into signal rows) was fixed before reporting numbers.

## 2026-12-18 — Setup branch `chore/dev-environment-init`

Scope: development workflow only. **No product code exists, so no product test has been run.**

| Command | Result |
|---|---|
| `python3 scripts/validate_workflow.py` | First run: 1 failure (my test expected casual approval text to print nothing; the hook correctly flags it as not approval, so the **test** was corrected, not the hook). Second run: 0 failures. A deliberately misplaced prompt file (status APPROVED in `drafts/`) was correctly reported as FAIL, then removed. |
| Manual secret grep over the tree | none found |
| `./scripts/check.sh` | workflow validation ran; Python/frontend tests and gitleaks SKIPPED (no toolchain / not installed) |

Not tested: the skills and hooks inside a fresh Claude Code session (hook JSON schema and skill discovery were not verified against the installed Claude Code version; the `claude` CLI is not on this machine's PATH).

Environment: macOS arm64, Python 3.13.9.


## ITERATION_002 (knock detector + clutter rejection) - run 2026-12-18 on branch `feat/knock-detector`
| Check | Result |
|---|---|
| `pytest` (all) | 167 passed after the security and QA fixes (115 from ITERATION_001 + 52 in `tests/test_detection.py`), 1 Starlette deprecation warning |
| `ruff check .` | clean |
| `npm run typecheck`, `npm run build`, `npm test` (Vitest) | pass / pass / 4 passed |
| Playwright e2e (network requests blocked) | 6 passed (5 existing run with the classic scenario + 1 new: knock -> CANDIDATE, generator decoy and clutter -> NO_CANDIDATE, UI equals API) |
| Held-out evaluation | see ENGINEERING_VALIDATION.md (ITERATION_002 section) and `eval_iter002_test.json` |
| ITERATION_001 localization unchanged | `git diff` of `src/subsurface/localization/` is empty; the old suite and its baseline guard still pass |
Not done: independent security review of the new code, independent QA pass, third review of ITERATION_001 items, network-physically-off run, mypy. The two ESC-50-dependent tests skip if the clip bank or the (git-ignored) model is missing.


### ITERATION_002 QA pass (2026-12-18)
Independent qa-engineer run: 139 passed, 0 skipped at HEAD 9f0e5b5; training re-run in a scratch copy reproduced the committed model to 1.5e-15 (deterministic to floating-point rounding, not bit-identical). Mutation testing: 6 of 11 breakages survived. After the fixes: 167 passed, ruff clean; our own mutation run (scratch copy) catches threshold-bin, table swap, line suppression, `_json_safe`, degenerate guard, fold separation, L2 and short-recording breakages. Playwright (6) and Vitest (4) were last run after the verdict rename, before these Python-only changes.

### After the security re-test (2026-12-18)
174 pytest passed, ruff clean, typecheck/build ok, 4 Vitest, 6 Playwright passed (network blocked in the e2e run).

### No-network run (2026-12-18)
**Method and limit:** the network could not be physically switched off from the session. Instead every command ran under a macOS `sandbox-exec` profile that denies all outbound network except loopback and local sockets. Proven first: with the profile, connections to 1.1.1.1 and 93.184.216.34 on port 443 failed with `PermissionError` and `curl https://example.com` failed (exit 6); loopback worked. Name resolution still answered through the system resolver, but no connection could follow. This is process-level denial, not a switched-off network card; repeat with Wi-Fi off before judging if you want the physical demonstration.

**Results under the profile:** 174 pytest passed; typecheck/build earlier; 4 Vitest passed; 6 Playwright passed (the e2e tests also assert no external requests); the real server started inside the sandbox and `/api/synth` + `/api/analyze` returned CANDIDATE for `knock_real` seed 3 and NO_CANDIDATE for `decoy_generator` seed 3; the UI page returned 200. A scan of the built page and JavaScript found no `http(s)://` URLs other than the W3C namespace strings.

Not covered: a real disconnected machine, other browsers, and the fresh-clone case (the ESC-50 bank and trained model are local-only and must be built offline from the downloaded dataset).

### ITERATION_004 (2026-12-18, before independent reviews)
22 Vitest (16 new layout tests: ellipse projection with a rotated region, projectors, arrivals, wording incl. a no-"confirmed" rule, depth-warning rule), 9 Playwright passed + 3 screenshot tests (skipped unless `SCREENSHOTS=1`): banner values equal the API, drawn target pixel is red at the recorded position in both views, decoy shows no target, clutter shows a rejected source, 3D tab works, flat array shows the depth warning and the 3D-array case does not, API errors appear in the banner, no external requests. A pixel test found and fixed a real bug (a label hid the target near the map edge). Not covered: other browsers, high-DPI beyond dpr 2, touch.

### ITERATION_004 review fixes (2026-12-18)
Applied the SEC-033..039 / QA-021..030 findings on branch `fix/iter004-review-findings`. Results: 174 pytest, ruff clean, typecheck and build clean, **74 Vitest** (draw tests use a recording mock canvas; no pixels), **10 Playwright passed + 3 screenshot tests** (run with `SCREENSHOTS=1`; screenshots regenerated and checked by eye). Mutation re-check of `layout.ts`: 15 targeted mutations (depth-rule thresholds and boundaries, floor, west/south sign, side-view ellipse axis, depth half-extent, stretch default, rejected-source rule, default speed, dropped summary text, "not measured" wording, NaN fail-safe) were all caught; QA's earlier run had 29 of 66 mutants surviving, and the other mutants from that run were not re-run. **Correction:** the earlier line "16 new layout tests" was wrong; the first ITERATION_004 commit added 18. Not covered: pixel-level rendering other than the target dot, other browsers, touch, projector. Independent re-review of these fixes has not been done.
Offline: the 74 Vitest and 10 Playwright tests also passed under the same `sandbox-exec` outbound-deny profile as before (external `curl` exit 7; loopback allowed). Process-level denial, not a switched-off network.

### ITERATION_007 (2026-12-18, branch `feat/structure-scene-sheet`)
After the independent security and QA reviews and their fixes: **280 pytest** (106 new: 46 scene/generator, 60 sheet/API), ruff clean, typecheck and build clean, **85 Vitest** (11 new), **16 Playwright passed + 3 screenshot tests skipped** (6 new: scene, sheet edit/undo/warning, AI-to-edited, bad file, hostile strings, truth refused). All suites also passed under the `sandbox-exec` outbound-deny profile (external `curl` exit 7; loopback allowed): process-level denial, not a switched-off network.
Mutation checks re-run after the fixes: R1 threshold 5 to 6, overlap tolerance 0.01 to 0.1, generator seed ignored, AI allowed to overwrite `edited`: all four caught (the QA agent's earlier run had them surviving). Other survivors from QA's list have new tests but were not re-mutated.
Honest limits: scene truth comes from our own rest model and a mechanism argument (best case); the arch truth is unverified until ITERATION_008; the 20 s validation budget is untested against a real worst-case scene (only a monkeypatched budget); the late-reply UI race has no automated test; no independent re-review of the fixes.

### ITERATION_008 (2026-12-18, branch `feat/stability-engine`)
Final run on this branch: **pytest 0 failures** (see Project_Status for the count), ruff clean, `tsc` clean, build ok, 90 Vitest. After the security fixes the structure e2e spec gained assertions; Playwright 18 passed, 4 skipped (screenshot specs), and Vitest 90 passed, both run under the `sandbox-exec` outbound-deny profile (external `curl` exit 7). That is process-level denial, not a switched-off network. Analytic checks pass: flat block margin min(mu, b/h), incline sliding at tan(theta) = mu (+-0.3 degrees). F1 against designated truth is 1.0 (30 scenes, 263 elements, 0 FP, 0 FN) and is **best case and weak evidence** (QA-046). Own mutation set: 17 of 17 caught after adding tests. QA's independent set: 33 mutations, 26 caught, 7 survived (QA-047). Independent oracle (two-layer piles, 556 removals): 5 misses, all within the 2 cm contact tolerance (QA-041) after fixing QA-040. Known open: QA-041 to 044, 047, SEC-051 residual. Nothing here is a safety assessment.

### ITERATION_009 (2026-12-18, branch `feat/cavity-routes`)
New `tests/test_structure_routes.py` (21 tests: known-answer lengths, diagonal cost, clearance at and below the limit, height rule, retreat pinch, exposure steering, squeezed corridor, victim inside a block or behind a thin wall, no-route cases, caps, determinism, weights, culling equals full computation, API). QA hand-computed three path lengths (0.9, 1.9414, 2.1071 m): exact. Their 6 mutations: 4 caught, 2 survived (an equivalent epsilon mutant, and the exposure term in the search cost; a steering test was added afterwards, not re-mutated). Full-suite counts are in Project_Status. Nothing here is a safety assessment; all routes are on simulated scenes.

### ITERATION_011 (2026-12-18, branch `feat/shoring-fos`)
New `tests/test_structure_shoring.py` (33 tests): closed forms at 1e-6 (UDL, point, cantilever, lateral, two-span prop reaction, two-stage superposition), Euler formula, hand calculation of the unshored Factor and of the staged roof strip, dense brute-force scan of the rescuer position, 1 m strip, snug props, uplift, single support refused, transitive load, bearing, NaN guard, wording. QA before the fixes: closed forms PASS; the staged-scene number was wrong (QA-055); 3 of 6 mutations survived (shear divisor, prop knock-down, lines across): pinned afterwards, not re-mutated. Full-suite counts in Project_Status. Nothing here is a safety assessment.

### ITERATION_013 (2026-12-18, branch `feat/tactical-ui-eval-report`)
`tests/test_eval_report.py` (8): every traced figure re-read from its JSON, report on disk equals the generated text, F1 recomputed from raw counts, one shoring row re-solved, wording grep, missing result file raises, limitations endpoint. Vitest +3 (commander text). Playwright +3: commander screen, mid-run failure and double click, whole demo script (4.9 s automated, offline). QA reviewer did not run lint, the full suites or the sandbox; full counts are in Project_Status.

### ITERATION_010 (2026-12-19, branch `feat/cnn-perception`)
`tests/test_perception.py` (about 35): convolution hand calculation, parity with torch (skipped if torch is absent), temperature scaling, save/load with tamper, shape, missing-key and non-finite checks, ECE by hand, temperature recovery, Wilson interval, renderer determinism, quality gate (dark, flat, blur rejected), whole-photo rule arithmetic, constants equal to the recorded evaluation JSON, no value below the threshold, absence and material never filled, cracks never detected, tile-count range, hostile inputs (base64, lengths, sizes), API suggestions-only, AI cannot overwrite a manual value, BUSY, missing model. Vitest (+3) and Playwright (+2: upload a generated photo, accept a suggestion, dark photo fills nothing, non-image refused, no external request). Measured model results are in EVAL_REPORT.md section 5b. Not covered: split-leakage test against the extracted patches (checked by hand by QA, see bug tracker), real collapsed-building photos.

### ITERATION_014 (2026-12-19, branch `feat/photo-overlay`)
`tests/test_overlay.py`: stride rule against a fixture shared with the frontend; grid validation (accepts a strided set, rejects 19 hostile cases: negative, equal to cols*rows, duplicate, unsorted, bool, float, string, None, 10^9, 5000 entries, grid 0/16/bool/float); hand-computed 5x4 grid (id 7 is row 1 column 2); listed tiles equal model output at or above 0.70 (random probabilities); whole-photo rule gating with reasons; user minimum above the measured precision removes shading; out-of-range and unusable photos; cracks and efflorescence never appear at 0.99; no grid gives the 010 response with `overlay` null; determinism; pinned constants equal `eval_overlay.json`; caveat range equals the recorded recall; API (sheet untouched, partial and hostile grids give 400/422, never 500). `frontend/tests/overlay.test.ts` (15): exact rectangles and round-trip hit-tests for landscape, portrait, square, strip and non-multiple sizes, boundaries, display scales 0.5/1.37/2, strided 15x15 to 192 ids and the bytes of exactly those tiles, distinct colour/pattern/outline, text. Playwright `e2e/overlay.spec.ts` (8): the tests marked (mocked) replace the answer of `/perceive` with a hand-built one, so they test the drawing and interaction contract and not the model (pixel colour at a known tile and none at an unshaded one, legend, caveat, equal text list, hover says tile probability and never precision, row click dims other classes, Escape and Enter, Tab focus, three no-highlight cases, injected markup stays text, malformed answer); two run the real server and model (grid sent as 15x10 with 150 ids, same-origin only, dark photo shows nothing). Measured: `docs/quality/eval_overlay.json` (test split scored once; shaded tiles overlap an annotated defect 0.74, 0.81, 0.69 with intervals 0.62 to 0.83, 0.68 to 0.90, 0.56 to 0.79). Not measured: redraw time (the in-browser timing I tried was unreliable); payload is under 40 KB for 450 shaded tiles. Not verified: collapsed buildings.

### ITERATION_015 (2026-12-19, branch `feat/route-tradeoff`)
New: `tests/test_route_tradeoff.py` (hand-computed risk 0.53 / 0.69, regime boundaries, time examples a to d, Pareto cases, order independence, golden regression of every pre-existing route key, hostile `speeds_m_s`, review-fix tests), `tests/test_route_tradeoff_report.py`, `frontend/tests/tradeoff.test.ts` (Vitest total 124 pass), `frontend/e2e/tradeoff.spec.ts` (6 Playwright pass; the (mocked) tests test the UI contract, not the model). Validation `docs/quality/ROUTE_TRADEOFF_REPORT.md`: 56 scenes, 51 with routes, invariants I1 to I7 hold on all 51; on the 25 generator scenes with routes safest never differs from fastest and most routes tie on time (reported, not tuned); constructed scenes: safest differs from fastest in 6 of 26.
Step-1 measurement: on `staged_cavity` seeds 0 to 2 every route is 1.7 to 2.0 m, all upright, travel 2.8 to 3.4 s, so all routes tie at 0.5 min: the live demo shows a tie.
**Not verified:** full pytest and full Playwright after the final review fixes were not completed (stopped for time at the developer's request); the offline-sandbox run was not repeated; no performance numbers were measured; the review fixes were not independently re-reviewed; QA agent pass not run. ITERATION_015 is therefore NOT marked COMPLETED.
