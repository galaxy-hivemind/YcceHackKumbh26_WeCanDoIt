# Security Audit Register

Code findings for ITERATION_001 are at the end of this file. Setup-level observations are in `INITIAL_REPOSITORY_AUDIT.md` (R1 public repo, R2 scanners missing).

## Lifecycle
DISCOVER → DOCUMENT → VALIDATE → PRIORITIZE → PLAN FIX → APPROVE → IMPLEMENT → RETEST → CLOSE

- Severity: Critical · High · Medium · Low · Informational.
- Status: Open · Confirmed · In Progress · Fixed · Verified · Accepted Risk · False Positive.
- Critical/High (including life-safety) block the release of the affected feature until resolved or explicitly reviewed by both developers.
- Never mark Fixed→Verified without an independent retest. No agent may dismiss a finding; only a developer may set False Positive / Accepted Risk, with a written reason. The auditor never edits code.

## Scanners (install per developer machine; absent tools are reported, not skipped silently)

| Tool | Purpose | Offline note |
|---|---|---|
| gitleaks | secrets in history/tree | local, offline |
| semgrep | static analysis | needs a locally stored ruleset offline |
| bandit | Python security lint | local |
| pip-audit | Python advisories | needs network or a cached advisory DB |
| npm audit | JS advisories | needs network |
| trivy fs | dependency/licence scan | needs a pre-downloaded DB offline |

## Finding template

```
### SEC-NNN — <title>
Category · Severity · Status · Component · File:line · Discovered in ITERATION_NNN
Description · Evidence · Reproduction · Impact · Remediation · Verification procedure
```

## Findings

(none)

---

## Findings — ITERATION_001 (independent review by the `security-auditor` agent, static, read-only; 2026-12-18)

The reviewer could not run code or scanners. No Critical or High finding. Statuses below are as of this commit; "Fixed" means changed and covered by `tests/test_security_hardening.py`, **not** independently retested (the lifecycle requires a second review before "Verified").

| ID | Severity | Title | Status | Change |
|---|---|---|---|---|
| SEC-001 | Medium | Unbounded CPU/memory in `localize` for validator-accepted inputs | Partly fixed at retest; gaps fixed afterwards as SEC-012/013 (re-retest pending) | channels ≤ 32, samples ≤ 300k, sensor coordinates ≤ ±200 m, solver grid/voxel×pair budget (`GRID_TOO_LARGE`), closure rounds ≤ 40, at most 2 concurrent analyses (503 `BUSY`) |
| SEC-002 | Medium | Upload cap enforced only after the whole body arrived | Verified (retest) | `Content-Length` over cap → 413 before parsing; chunked uploads refused (411). Residual: a client that lies about Content-Length is not stopped by this check |
| SEC-003 | Medium | dtype expansion and count-only store eviction | Partly fixed at retest; gaps fixed afterwards as SEC-012/013 (re-retest pending) | `.npy` header shape/dtype checked before allocation; recording store also capped at 256 MB |
| SEC-004 | Medium | Region and "DETECTED" shown as more certain than validated | Partly fixed | UI now says "model-based region, calibrated on synthetic data only, coverage 66–100 %"; synthetic best-case note shown. Still open: the badge still reads DETECTED (renaming left to the developers); the 0.17 factor shrinks the raw covariance (documented in D-009) |
| SEC-005 | Low | Host not validated (DNS rebinding); missing Origin allowed | Verified (retest) | exact Host allow-list (`127.0.0.1:8765`, `localhost:8765`). Missing Origin is still allowed for non-browser clients (by design). The allow-list pins port 8765 |
| SEC-006 | Low | Malformed `meta_json` gave an untyped 500 | Verified (retest) | typed `BAD_FILE_FORMAT`; id/type/unit lengths clipped |
| SEC-007 | Low | Unbounded amplitude → NaN/Inf → 500 | Verified (retest) | `|sample| ≤ 1e12` else `NUMERIC_RANGE` |
| SEC-008 | Low | Demo is a matched-model best case; depth/SNR range only a warning | Partly fixed | synthetic note added in UI. Open: demo cannot yet vary true velocity vs prior; no downgrade outside the validated range |
| SEC-009 | Info | CSP/header gaps | Partly fixed | `base-uri 'none'`, `form-action 'self'`, headers also on early/error responses. Open: inline styles still need `'unsafe-inline'` |
| SEC-010 | Info | Unescaped innerHTML fields (server constants today) | Verified (retest) | status, class name and QC flags now escaped. No e2e test with a hostile sensor id yet |
| SEC-011 | Info | Tests did not prove several claims | Partly fixed | new tests for each fix above. Open: `test_api.py` `or` assertion on band validation; forged-zip-header case |

Not covered by the review or by us: dependency advisories (no pip-audit / npm audit run), gitleaks (not installed), Starlette multipart/NaN behaviour (stated from framework knowledge, not exercised), the chunked-upload refusal against a real uvicorn.

### Retest (independent `security-auditor`, static, 2026-12-18)
No Critical or High. Verified: SEC-002, 005, 006, 007, 010. Partly fixed: SEC-001, 003 (see below), 004, 008, 009, 011 (as already documented). The retest also noted the regression tests would fail without their fixes, except that the semaphore/503 path and chunked/411 path had no test.

| ID | Severity | Title | Status |
|---|---|---|---|
| SEC-012 | Low | Header-only `.npy` check could be bypassed by a raw zip member named `data`; `sensor_positions` header unchecked | Verified (retest 2): unexpected zip members refused, headers of `data` and `sensor_positions` checked before `np.load`, total elements capped (4M). Tests added |
| SEC-013 | Low | Grid budget ran after all pairwise GCC-PHAT; memory comment understated the peak | Verified (retest 2): budget now checked before the GCC loop (test proves GCC is not called), `MAX_VOXEL_PAIRS` cut to 8M, comment corrected. Not measured: real peak RSS/time for a 32-channel upload |
| SEC-014 | Info | `testserver` in the production Host allow-list | Verified (retest 2): removed; tests inject the Host header |

Also added tests for the 503/`BUSY` path (slots not leaked), Host case/port/dot variants and `Origin: null`. The misnamed zip test was renamed to `test_oversized_uncompressed_member_rejected` (it checks the uncompressed-size cap, not a forged header). Still open: chunked/411 test and a real-uvicorn test, the `or` assertion in `test_api.py`, JSON bodies up to ~33 MB are read before validation (low impact).

### Retest 2 (independent `security-auditor`, static, HEAD 6256f16)
No Critical, High or Medium. Verified: SEC-012, 013, 014 (zip edge cases, header versions, n*t arithmetic, budget uses the same usable-channel positions as the solver, new `coplanar` option and UI changes: no new findings). New findings, all fixed afterwards and covered by tests (not reviewed a third time):

| ID | Severity | Title | Status |
|---|---|---|---|
| SEC-015 | Low | "Before allocation" tests only asserted the error code, so removing the early header check would not fail them | Fixed: test now makes any array load fail the test; forged-header, negative-dim, duplicate/`../`/case-variant member-name tests added. Mutation check (guard removed in a scratch copy): 7 tests fail |
| SEC-016 | Info | `fs`/`meta_json` headers unchecked; negative dims not rejected | Fixed: all four members' headers are checked (non-negative dims, allowed dtype, declared size <= stored size, `fs`/`meta_json` scalar) |
| SEC-017 | Info | Grid-budget rejection raised instead of returning `INVALID_INPUT`; 32-channel cap advertised but a realistic 32-channel array is always over the voxel-x-pair budget | Partly fixed: `localize` now returns `INVALID_INPUT` with `GRID_TOO_LARGE`. Effective channel limit (about 13 channels at realistic extent) is not yet documented; no wall-clock cap on `localize` (2 concurrent runs max) |

Open after retest 2: SEC-004 (DETECTED wording, synthetic-only calibration), SEC-008 (matched-model demo, no downgrade outside 2-8 m), SEC-009 (`style-src 'unsafe-inline'`), SEC-011 (`or` assertion in `test_api.py`), SEC-017 remainder. SEC-001 and SEC-003 are now closed apart from the measurements nobody has taken (peak RSS/time for a 13-channel x 300k upload) and the absent wall-clock cap. Nothing was executed by the reviewer.

---

## Findings — ITERATION_002 (independent `security-auditor` review, static, read-only; 2026-12-18; commits 9a9c947..cb11219)

No Critical or High. No regression of SEC-001..017 reported. Statuses below are after our fixes; **none has been independently retested** (Fixed, not Verified). The reviewer executed nothing.

| ID | Sev. | Title | Status | Change / evidence |
|---|---|---|---|---|
| SEC-018 | Medium | Detector applied outside its validated domain with no warning (fs, band, length, array) | Fixed (retest pending) | New `inside_training_domain` test. A band other than 40-800 Hz, or fs below 2 kHz, gives `INSUFFICIENT_DATA` and no verdict. Other sample rates are resampled to 4 kHz and flagged. Length outside 2-10 s and a sensor layout different from the training array are warnings only (not blocking). **Reproduced before the fix:** a 100-1500 Hz band override on a clean recording returned CANDIDATE. UI option text no longer says "~95%". |
| SEC-019 | Medium | Negative verdict name and recall default can mislead (absence read as "nobody there") | Fixed (retest pending): verdict renamed `NO_SURVIVOR_SIGNAL` -> `NO_CANDIDATE` by developer decision (2026-12-18); default mode `recall` kept by developer decision (D-015, accepted cost: ~33% coherent-clutter false alarms in that mode, synthetic data) | Every negative headline now ends "Absence of a candidate is not evidence that nobody is there."; rejected-source coordinates are shown as a warning line. Rename and default decided (D-014, D-015). |
| SEC-020 | Low | Decoys drawn with a "true source" marker; typed x/y/depth silently ignored in scenario mode | Fixed | Decoy ground truth is not drawn; position/noise/array inputs are disabled in scenario mode with a note (e2e asserts it). |
| SEC-021 | Low | `pickle` cache in `train_detector.py`; stale cache could train on old-pipeline beams | Fixed | Replaced by `detection/cache.py`: plain arrays (`allow_pickle=False`), header with n-train/n-tune and a code fingerprint; mismatches are refused (unit tests + CLI check). Old pickle files deleted. `rg pickle scripts src` finds only comments. |
| SEC-022 | Low | Possible unhandled numeric edge cases (underflow, NaN/inf in JSON) | Fixed (hardening) | Features are scale-invariant; a degenerate beam gives `INSUFFICIENT_DATA`; `_json_safe` maps NaN/inf to null. **Not reproduced:** scaling data by 1e-100..1e-300 already returned `INSUFFICIENT_DATA` before the fix; reachability of the reviewer's ZeroDivisionError remains unconfirmed. |
| SEC-023 | Low | ESC-50 bank not validated (size, shape, empty selection) | Fixed | `load_bank` caps size, checks shapes and that every role/fold is non-empty, raises typed errors (tests with junk and missing-fold banks). |
| SEC-024 | Info | Uploads used the legacy path (no clutter tests) when "Classic" was selected | Fixed | Uploaded files always go through `/api/analyze`. |
| SEC-025 | Info | New inline `style=` relied on `'unsafe-inline'`; missing model/bank needs ESC-50 on a fresh clone | Partly fixed | Inline style in `renderVerdict` moved to a CSS class. SEC-009 (inline styles in `index.html`) stays open. The ESC-50 dependency is documented (D-013, README). |

Not verified by the reviewer or by us: runtime/peak memory of `/api/analyze`, dependency advisories, behaviour with the network physically off.

### Re-test of SEC-018..025 (independent `security-auditor`, static, read-only; 2026-12-18; HEAD 3f4490a)

No Critical, High or Medium. SEC-018, 019, 021, 022, 023, 024: **Verified** (code and test). SEC-020: verified in code; the missing decoy-marker assertion was added (e2e now checks `data-truth` is empty on a decoy). SEC-025: still partly fixed, SEC-009 (inline styles, CSP `'unsafe-inline'`) remains open. The auditor could not run git: we checked ourselves that no data, model or audio file is tracked (`git ls-files data models '*.wav' '*.npz' '*.pkl'` is empty) and that `src/subsurface/localization` and `signal` have no diff against the ITERATION_001 base.

| ID | Sev. | Title | Status | Change / note |
|---|---|---|---|---|
| SEC-026 | Low | Missing ESC-50 bank gave `BAD_FILE_FORMAT` for some `knock_synth` seeds | Fixed (retest pending) | `load_bank` raises `BANK_MISSING` with the build instruction for any scenario; `test_sec026_*` |
| SEC-027 | Low | Verdict still given for unusual wave speed, layout or length with only a note | Fixed (retest pending) | Wave speed outside 2500-3500 m/s is now a domain note; any note is appended to the headline as "Caution: outside the evaluated conditions". Still not decisive by design |
| SEC-028 | Info | Resampling: 1% rate tolerance silently accepted; very long inputs could exceed the sample cap after upsampling | Accepted | Resource use bounded (no DoS found). Realistic 44.1/48 kHz now tested. Tolerance is stated in the note; not changed |
| SEC-029 | Info | Cache unauthenticated; fingerprint did not cover the clip bank | Partly fixed | Fingerprint now includes the bank file hash and numpy version. Still a trusted-local file with no size caps (documented) |
| SEC-030 | Info | Bank size cap is on file size, not decompressed size | Accepted | Local, git-ignored, built by our own script (uncompressed) |
| SEC-031 | Info | `_json_safe` ignored numpy float32/arrays; UI `toFixed` on null score | Fixed | numpy branches added and tested; UI uses `fmt()` |
| SEC-032 | Low | Test gaps (decoy marker, 44.1/48 kHz, model-skipped test) and UI hides the ~33% clutter cost of `recall` | Partly fixed | Tests added (marker, 44.1/48 kHz). **Open:** the UI option text still does not state the clutter false-alarm cost (a wording decision, D-015) and no UI test covers the upload switch |
| SEC-033 | Medium | ITERATION_004: per-sensor arrival labels/colours are modelled from the estimate but read as measurements; silent `|| 3000` speed default | Fixed (not independently retested) | Labelled "modelled arrival"; caption, legend, summary say "computed from the estimate, not measured"; no arrival shown without a fitted speed (tests: wording, speeds 0/-5/NaN) |
| SEC-034 | Low | `fail()` left the previous candidate on screen; a throw in `showAnswer` left the result panel unrendered | Fixed (not independently retested) | `clearMaps()` on error; `showAnswer` wrapped in try/catch with a "cannot draw" banner; e2e checks the maps clear after an API error |
| SEC-035 | Low | Missing 90% region hidden silently; "90% region" not marked model-based/synthetic; no validated-range caveat | Fixed (not independently retested) | "uncertainty unavailable" on banner and both drawings; caption says model-based, synthetic-calibrated; caveat when depth is outside 2-8 m |
| SEC-036 | Low | "dig here" imperative label | Fixed | Now "candidate spot (verify first)"; e2e and unit tests assert "dig here" never appears |
| SEC-037 | Low | "not to scale" note and depth warning could overlap on narrow canvases | Fixed | On separate lines; unit test checks the vertical gap |
| SEC-038 | Info | Classic mode shows the candidate banner without saying no decoy test ran | Fixed | Banner caveat "Classic mode: no decoy or clutter test was run." |
| SEC-039 | Info | Plan/side grid loops unbounded for ~1e15 coordinates | Fixed | Hard cap of 60 grid lines; unit tests draw with 1e15, 1e6 and 1e-4 extents |

Not verified by the auditor or by us: runtime memory/time of the resample path, a network-physically-off run, dependency advisories.

## ITERATION_007 (Part B scene model and feature sheet), independent review 2026-12-18
Static review by `security-auditor` of commit 101622b (0 Critical, 0 High, 2 Medium, 5 Low, 3 Info). Fixes below were applied by the main session; **not independently re-reviewed**. Not run by the auditor: timings, TypeError and RecursionError paths (we reproduced the huge-integer and unhashable cases in tests).

| ID | Sev | Finding | Status | Evidence / note |
|---|---|---|---|---|
| SEC-040 | Medium | Scene check could cost minutes of CPU (up to 20 000 near pairs, LP per pair, run 2-3 times, no time limit) | Fixed (not retested) | Validation runs once and is cached; 20 s wall-clock budget (`VALIDATE_BUDGET_S`) returns `SCENE_TOO_LARGE`; early exit after 6 overlaps. Tests: cached-once, budget, pair cap. **Open:** near-pair scan is still a Python double loop and each LP is ~ms; a crafted scene can still hold one of 2 slots for up to 20 s |
| SEC-041 | Medium | An uploaded scene could carry its own `truth` and the UI drew it as "designated test truth" | Fixed (not retested) | `Scene.from_dict(allow_truth=False)` refuses `truth` in files; only the generator sets it. UI label says "built-in simulated cases only"; notice says loaded files are not verified. Pytest, API and Playwright tests |
| SEC-042 | Low | Unhashable JSON values (list/dict) in material, kind or keystone gave HTTP 500 | Fixed | `isinstance(str)` checks; tests for each |
| SEC-043 | Low | `truth.assumptions` unvalidated (size, depth); `json.dumps` round trip on import | Fixed | Flat dict, at most 10 entries, short names, scalar values; import passes the dict directly. Tests |
| SEC-044 | Low | Import replaces the sheet, bypasses the AI-protection rule, cannot be undone; provenance is self-asserted | Partly fixed | Import is now one undoable log step. **Accepted:** an imported file may assert any `source`/`updated_by` (local single-user tool); the UI shows provenance as recorded, not as verified |
| SEC-045 | Low | Busy returned 422 (Part A returns 503) | Fixed | 503 with code `BUSY`; test |
| SEC-046 | Low | A late reply could show the previous scene's sheet in the new scene | Fixed | Replies are ignored unless the scene id still matches (edit, undo, import). Not covered by an automated test (timing race) |
| SEC-047 | Info | `_SID` regex matched a trailing newline | Fixed | `fullmatch`; test |
| SEC-048 | Info | Unknown-key names echoed in errors; bidi characters in names; LRU eviction mid-edit | Accepted | Rendered with `textContent`; bounded store |
| SEC-049 | Info | Wording | No action | Notices present; "victim (given)" is honest |
| SEC-050 | Medium | 008: the 90 s analysis budget was checked only between solves; HiGHS had no time limit; contact building unbounded; timeout returned `SCENE_TOO_LARGE` | Fixed | `time_limit` passed to every `linprog` (status 1 = timeout), deadline checked per contact pair, `MAX_LP_COLUMNS = 20000` cap, new code `ANALYSIS_TIMEOUT`; 4 tests. Not measured against a worst-case hostile scene beyond QA's 60-block runs (refused cleanly at about 92 s, 200-350 MB) |
| SEC-051 | Medium | 008: one analysis slot, no cancellation, any local client can hold it; GIL behaviour during a solve not verified | Partly fixed | Identical repeat requests are served from a per-structure cache; the slot and the 90 s cap remain. **Open:** no per-client limit, a worker thread cannot be cancelled, and whether `/api/health` stays responsive during a solve is not measured. Loopback only |
| SEC-052 | Medium | 008: unknown or zero reserve read as "no loss" (ratio 1.0; solver failure became 0.0) | Fixed | Zero reserve before removal gives ratio 0; a non-optimal margin solve raises an error; tests with a mocked solver |
| SEC-053 | Low | 008: an element already unstable at typical friction could read as low risk | Fixed | Forced red, p = 1, reason "Already unstable"; test |
| SEC-054 | Low | 008: what-if friction accepted up to 1.5, far outside the sampled range | Fixed | Limited to 0.8; response echoes `mu_in_sampled_range` and `damage_table_status`; tests |
| SEC-055 | Low | 008: friction range and model limits not disclosed in the UI | Fixed | `st-assumptions` line and damage-table status always shown; Playwright assertion |
| SEC-056 | Info | 008: request models | Fixed | `extra="forbid"`, id pattern |
| SEC-057 | Info | 008: damage factors only lower friction; sheet is validated | No action | |
| SEC-058 | Info | 008: numbers interpolated into innerHTML unescaped (not exploitable) | Fixed | Wrapped with `esc(String(...))` |
| SEC-059 | Medium | 009: grid and exposure loops over every cell for every element ignored the 20 s deadline; 500 elements x 400k cells could pin the analysis slot | Fixed | Deadline checked per element in both loops, only the element's bounding box (grown by the margin) is evaluated; tests (timeout code, culled result equals the full computation). Not timed on a worst-case scene |
| SEC-060 | Low | 009: weights of 1e308 made the sum infinite and every score 0 | Fixed | Each weight limited to 0..1e6, at most 8 keys; test |
| SEC-061 | Info | 009: a timeout mid-search discards routes already found; timeout status mapping not re-checked | Accepted | Returned as a typed error, no partial result |
| SEC-062 | Low | 009: "keeps clear of every element that could be a keystone" and UI assumptions wording | Fixed | Reason now says "at least 0.4 m (assumed margin) from elements flagged as possible keystones"; UI states clearance and margin are assumed, voxel rounding, and that rescuer load is not modelled |
| SEC-063 | High | 011: the 200 kg rescuer load was spread over the full element width, so on a wide slab the result was effectively the self-weight Factor | Fixed | Analysis is a 1 m wide strip (`STRIP_WIDTH_M`): dead load scaled to the strip, the whole 200 kg on it; props one per strip; test (a 6 m wide slab gives the same Factor as a 1 m one) |
| SEC-064 | High | 011: props carried dead load they would not carry in practice, overstating the benefit of shoring | Fixed | Two-stage OpenSees analysis: dead load on the supports, props installed snug at their current deflection, then rescuer and aftershock loads. Props cannot relieve existing overstress; warning if the beam is below 1 unshored; tests (snug prop takes the whole later load, dead-load moment unchanged) |
| SEC-065 | High | 011: supports and walls assumed sound; "target reached" could read high while walls fail | Partly fixed | Summary starts "Beam only" and says walls are not checked; bearing check under each support (assumed strengths); warning if a support is flagged as a keystone by a cached stability analysis. **Open:** wall stability, connections and ground are not checked |
| SEC-066 | Medium | 011: a single support was taken as built in | Fixed | Refused: "needs at least two supports" |
| SEC-067 | Medium | 011: uplift accepted; load from upper storeys beyond the first level omitted | Fixed | Unilateral contact (a prop or wall that would pull the beam down is left out and re-solved; fewer than two supports left = failing); load from elements resting on elements is counted transitively; tests |
| SEC-068 | Medium | 011: "+-20 %" range understated the uncertainty | Fixed | Renamed "beam-strength sensitivity only" in the API and UI, one decimal |
| SEC-069 | Medium | 011: NaN or non-converged results unchecked | Fixed | Non-finite results raise a typed error; test with a patched solver |
| SEC-070 | Low | 011: mesh refusal message misleading; solve count not timed on a worst case | Partly fixed | Clear message; deadline checked before every solve; **not timed** on a hostile scene |
| SEC-071 | Low | 011: target 1.0 allowed (zero margin) | Fixed | Target 1.2 to 5; the rescuer mass is shown with the result |
| SEC-072 | Info | 011: XSS, slot reuse | No action | `textContent`; shared analysis slot |
| SEC-073 | Medium | 013: "shoring cannot be modelled" message overwritten by "Waiting for the Factor of Safety" | Fixed | `shoreMsg` state; message shown after REFINED |
| SEC-074 | Low | 013: stale replies could write to the DOM in a catch before the `live()` check | Fixed | Writes after the await are guarded by `live()` |
| SEC-075 | Low | 013: repeated heavy analysis from the UI | No action | Analyze, routes and shore share a one-at-a-time slot (busy answer); API bound to 127.0.0.1 |
| SEC-076 | Low | 013: seed input not clamped client-side | Fixed | truncated and clamped to 0..2^31-1 |
| SEC-077 | Info | 013: result JSON not signed (hand-edited file would pass the hash table) | Partly fixed | JSON records script, seeds and runs and the report prints them; no signature, accepted for a prototype |
| SEC-078 | Info | 013: `--out`, `--seeds`, `--runs` of the developer script unbounded | Accepted | Developer CLI, no user input reaches it |
| SEC-079 | Medium | 010: measured precision reported for photos far outside the measured tile count (4 to 30 tiles) | Fixed | Suggestions only for 75 to 192 tiles; otherwise "ask the soldier" with an explanation; test |
| SEC-080 | Medium | 010: point precision shown as "confidence" without its interval or prevalence caveat | Fixed | Note shows the 95% interval; DOMAIN_GAP states the prevalence caveat; band stays "medium" at most |
| SEC-081 | Low | 010: threshold slider compared with a constant, suggesting tuning that does not exist | Fixed | Relabelled "minimum measured precision" |
| SEC-082 | Low | 010: minor/light chosen from a small area share can under-call local damage | Partly fixed | Note says a small area can hide severe damage, confirm it; 25% cut-off remains an assumption |
| SEC-083 | Low | 010: /perceive had no concurrency limit | Fixed | At most two at once, else 503 BUSY; test |
| SEC-084 | Low | 010: browser decodes a huge-dimension image before checking size | Fixed | Rejected above 100 megapixels after decode (client-side only; the decode itself is not avoided) |
| SEC-085 | Info | 010: `source:"ai"` is client-asserted on PATCH /sheet | Accepted | Local single-user tool; the label is a convention, not integrity |
| SEC-086 | Info | 010: weights absent on fresh clone (non-commercial data), checksum is corruption check only; explicit allow_pickle in eval script | Fixed / documented | `MODEL_MISSING` typed error; D-025; `allow_pickle=False` explicit |
| SEC-087 | Medium | 014: caveat quoted patch-level recall (0.36 to 0.48) while the overlay itself covers only 21% to 34% of annotated tiles | Fixed | Caveat states 21% to 34%; test pins it to `eval_overlay.json` |
| SEC-088 | Low | 014: evaluation script could overwrite the test result; tune run shared the output path | Fixed | Tune writes to `data/cache`; existing result needs `--force` |
| SEC-089 | Low | 014: failed second read left the previous photo and suggestions visible | Fixed | Cleared before the request; Playwright test |
| SEC-090 | Info | 014: comment said the photo stays in the tab although 32 x 32 tiles go to the local server | Fixed | Wording corrected |
| SEC-091 | Low | 015: a huge integer in `speeds_m_s` gave 500 after the analysis | Fixed | Values bounded in the request model; test |
| SEC-092 | Medium | 015: green "good" quadrant on the risk-time chart read as acceptable | Fixed | Tint removed |
| SEC-093 | Low | 015: `time_note` hard-coded the default speeds | Fixed | Built from the speeds used; test |
| SEC-094 | Low | 015: BEATEN compares nominal times, ranges can overlap | Mitigated | Stated in `ranking_note`; no robust-dominance flag yet |
| SEC-095 | Low | 015: a tie for lowest risk or time gets one label by tie-break | Accepted | Table shows equal ranks |
| SEC-096 | Low | 015: `lower_risk` used the rounded exposure | Fixed | Unrounded flag carried; test. The ITERATION_009 verdict has the same pattern (open) |
| SEC-097 | Low | 015: caveat missing in some sentence branches; plan label said "safest" | Fixed | Caveat in all branches; plan label "lowest risk"; test |
| SEC-098 | Info | 015: 422 `loc` can echo a hostile dict key | Open | Bounded by body cap |
| SEC-099 | Low | 015: route list shows 3 but labels cover up to 10 | Fixed | Commander shows all returned routes |
| SEC-100 | Info | 015: time measured to the zone edge, which differs by route for a large zone radius | Open | Disclosed; the UI uses 0.5 m |
