# Project Status

Last updated: 2026-12-18 · Updated by: ITERATION_001 session (Developer unconfirmed)

| Field | Value |
|---|---|
| Phase | 1 — ITERATION_001 victim localization implemented, status VERIFYING (not COMPLETED) |
| Milestone | M0: workflow, docs, quality and security infrastructure |
| Latest completed iteration | none. ITERATION_001 is VERIFYING: implemented and tested, see gaps below |
| Latest test result | 115 pytest, 4 Vitest, 5 Playwright pass; ruff clean (see [TEST_REPORT.md](../quality/TEST_REPORT.md)). Synthetic data only |
| Offline validation | Automated: browser non-loopback requests blocked and counted (0), Python non-loopback sockets blocked. Not yet tried with the network physically disabled |
| Open Critical/High security findings | 0. SEC-001..014 (Medium and below): retested once, 5 verified, rest partly fixed or fixed awaiting re-retest — [SECURITY_AUDIT.md](../quality/SECURITY_AUDIT.md) |
| Open functional bugs | 0 recorded — [BUG_TRACKER.md](../quality/BUG_TRACKER.md) |

## Git state
- Branch `chore/dev-environment-init`, pushed to `origin`. **PR #1 is open** (https://github.com/galaxy-hivemind/YcceHackKumbh26_WeCanDoIt/pull/1), base `main`, **not merged**. Nothing deployed.
- Remote `main` was created as an empty root commit so the PR has a base; it was merged into the branch (no force-push).
- A later local commit adds `PRD.md` (v0.2) and these status updates. **That commit is not pushed**; PR #1 does not contain it until pushed.

## Completed
- Repository audit, stack proposal, architecture, workflow tooling (in PR #1, unmerged).
- `PRD.md` v0.2 written from handbook pp. 38–40 (committed locally, unpushed). Specification only; no requirement is implemented or verified.

## In progress
- ITERATION_001 (branch `feat/victim-localization`, local commits, not pushed): synthetic generator, GCC-PHAT, consistency check, TDOA grid + Gauss-Newton, uncertainty, FastAPI, Three.js UI. Measured on synthetic data only ([ENGINEERING_VALIDATION.md](../quality/ENGINEERING_VALIDATION.md)).
- **Why not COMPLETED:** (1) two security retests done (no Critical/High/Medium open); SEC-015..017 fixes have no third review and SEC-004/008/009/011 remain open; (2) the `qa-engineer` pass ran and found 9 gaps (QA-001..009 in BUG_TRACKER.md; 4 Medium: criterion-2 SNR test, no regression guard, untested z<0 refinement constraint, thin UI e2e); (3) regression guard and QA-001..007 tests now exist (QA-008/009 open); (4) never run with the network physically off; (5) SEC-004/008 wording decisions (e.g. renaming DETECTED) are for the developers.
- Review of PR #1 and of PRD open questions (see PRD §24).

## Pending
See [FEATURE_BACKLOG.md](FEATURE_BACKLOG.md) and [ROADMAP.md](ROADMAP.md). No product feature is implemented.

## Blocked / decisions needed
- PRD §24 open questions (blind-file format, SNR definition, keystone ground truth, localization pass threshold).
- Spikes: PyBullet/OpenSeesPy on Python 3.13 arm64 offline, Yjs LAN sync.
- Revise D-002 and the P2P-unscoped notes (they conflict with the handbook; see PRD §24).
- Confirm the stack (D-001) and repo visibility (public) with both developers.
- Install scanners on both machines; confirm runtime versions.

## Next recommended tasks
1. Review and merge the setup PR; decide whether to push `feat/victim-localization`.
2. Independent retest of the security fixes and a QA pass, then complete ITERATION_001.
3. `/feature` for ITERATION_002 (generator decoy rejection).


## ITERATION_002 update (2026-12-18, branch `feat/knock-detector`, local, uncommitted, not pushed)
- Status **VERIFYING** (not COMPLETED): knock detector (NumPy logistic regression on a steered beam), generator line suppression, decoy-test evidence, `/api/analyze`, four new website scenarios (knock, generator decoy, clutter decoy, noise only) with three operating points.
- Verified today: 174 pytest, ruff, typecheck, build, 4 Vitest, 6 Playwright pass; held-out fold-5 evaluation in [ENGINEERING_VALIDATION.md](../quality/ENGINEERING_VALIDATION.md). Website runs at http://127.0.0.1:8765 after `uv run python -m subsurface.api.app`.
- Honest result: coherent ESC-50 clutter false alarms drop from 78% (ITERATION_001 localizer) to 3-4% (strict/balanced) or 33% (recall mode); generator and noise-only decoys 0/150 and 0/100 in all modes (already 0 before); **recall is not higher than the ITERATION_001 baseline** (equal in plain flood noise in recall mode, lower with a second coherent source or in strict/balanced modes).
- Open: independent security review and QA pass of the new code; ITERATION_001 closure items; real through-rubble data never tested; defaults D-012 to confirm.
- Security review of ITERATION_002 done (SEC-018..025: 2 Medium, 4 Low, 2 Info, none Critical/High). Mechanical fixes applied and tested (139 pytest, 6 Playwright pass); rename and default mode were decided afterwards (D-014, D-015). Not independently retested.
- Decisions made: negative verdict is `NO_CANDIDATE` (D-014); default mode stays `recall` (D-015). SEC-019 is now Fixed (retest pending). Remaining before COMPLETED: independent retest and QA pass, network-physically-off run.
- Independent QA pass done (QA-010..020): 6 of 11 mutations had survived; fixes and 28 new tests added, all 8 checked mutations now caught; 167 pytest pass. New finding recorded honestly: counting only hits within 1.5 m of the buried source, recall mode (67/56/47 of 100) is level with the baseline (69/59/48), not higher. Still open: ROC on the tuning fold (QA-011), uniform error shape (QA-008/017), memory measurement (QA-009/020), network-off run, independent security retest.
- Security re-test of SEC-018..025 done: all verified; new SEC-026..032 (3 Low, 4 Info): Low items fixed and tested (174 pytest, 4 Vitest, 6 Playwright pass). Open: SEC-009, SEC-032 UI wording of the recall clutter cost, ROC (QA-011), uniform error shape, memory measurement, network-off run.
- No-network run done under a macOS sandbox profile (outbound denied except loopback; not a physically switched-off network): 174 pytest, 4 Vitest, 6 Playwright and the live server all pass; no external URLs in the built UI. Remaining before COMPLETED: developer sign-off, and the open items listed above.
- **ITERATION_002 COMPLETED** (2026-12-18, on the developer's instruction). Prompt moved to `docs/prompts/completed/`. Caveats are listed in its closing amendment. Next features need a `/feature` draft and an exact `APPROVE ITERATION_NNN`; candidates: P2P LAN squad sync and EVAL_REPORT.md.
- ITERATION_004 (judge-readable position view) implemented: answer banner, top-down map, side view with depth bar and "dig here", 3D kept as a tab, depth-uncertainty warning. Checks so far: 174 pytest, ruff, typecheck, build, 22 Vitest, 9 Playwright (+3 screenshot tests) pass. Not yet done: independent security and QA reviews, offline run, developer check that a first-time viewer can read the screen.
- ITERATION_004 review fixes applied on `fix/iter004-review-findings` (SEC-033..039, QA-021..030): modelled-arrival labelling, maps cleared on error, label placement that avoids marker/sensors, 12 px text floor, fail-safe depth rule, bounded loops. 174 pytest, ruff, typecheck, build, 74 Vitest, 10 Playwright pass, also under the network-deny sandbox. **Still open for ITERATION_004:** independent re-review of the fixes, informal first-viewer readability check, QA-028 (sensors on the side view not snapped to ground) and QA-029 (cosmetic). Status stays IMPLEMENTING until those are done.


## ITERATION_007 update (2026-12-18, branch `feat/structure-scene-sheet`, pushed after this entry, no PR)
- Status **IMPLEMENTING -> VERIFYING**: scene model, six seeded rubble cases with designated truth, editable feature sheet (provenance, 7 consistency rules, undo, export/import), `/api/structure/*`, and the "Structure (Part B)" tab are built and tested (280 pytest, 85 Vitest, 16 Playwright; also under the network-deny sandbox).
- Independent security review (SEC-040..049: 2 Medium, 5 Low, 3 Info) and QA pass (QA-031..039) done; fixes applied and tested. **Not independently re-reviewed.** Open: QA-034 (raw pydantic shape on bad request bodies), QA-039 (arch truth unverified until ITERATION_008), SEC-040 residual (a crafted scene can hold a slot up to 20 s), SEC-044 accepted limit.
- No stability or keystone computation exists yet (ITERATION_008). Everything Part B shows is simulated or entered by hand.
- Decision for the developers: criterion 3 reading (QA-038): first manual entry stays `manual`; only a person changing an AI or already-edited value becomes `edited`.

## ITERATION_008 update (2026-12-18, branch `feat/stability-engine`, stacked on `feat/structure-scene-sheet`)
- Status **IMPLEMENTING -> VERIFYING**. Built: rigid-block limit-equilibrium solver, keystone map, removal ranking, what-if, Monte Carlo over friction with an unreviewed damage table, analyse and what-if API, UI panel. See `docs/architecture/STABILITY_ENGINE.md` and decisions D-018 to D-020.
- Independent security review (SEC-050..058) and QA pass (QA-040..047) done; Medium and High findings fixed except those listed open. **Fixes not independently re-reviewed.**
- Open: QA-041 (2 cm contact tolerance is non-conservative), QA-042 to 044, QA-047 (mutation survivor tests), SEC-051 residual. Practical limit about 24 to 30 elements (QA-044).
- Fixed in the 007 generator: the lean-to scene leaned away from the wall and the wall was too thin; recorded in the architecture doc.
- Offline: Vitest and Playwright pass under the outbound-deny sandbox profile. 354 pytest, 90 Vitest, 18 Playwright (4 skipped screenshot specs).
- Not verified: pytest under the sandbox, performance on worst-case scenes beyond QA's runs, anything on real rubble. All results come from simulated scenes.

## ITERATION_009 update (2026-12-18, branch `feat/cavity-routes`)
- Status **IMPLEMENTING -> VERIFYING**: cavity occupancy grid, hand-written A* route search, K distinct ranked routes with reasons, retreat check, `/api/structure/{sid}/routes`, plan view with route lines. See `docs/architecture/STABILITY_ENGINE.md`.
- Short independent security review (SEC-059..062) and QA pass (QA-048..054) done; High and Medium findings fixed. **Fixes not independently re-reviewed.**
- Not built: synthetic drone-shot depth images, digging routes by removing blocks, a 3-D route overlay (plan view only). Clearance and score constants are assumptions. Open: QA-050, QA-052.
- Verified at this commit: 375 pytest, 91 Vitest, 19 Playwright (4 skipped screenshot specs), ruff and tsc clean; Vitest and Playwright also pass under the outbound-deny sandbox profile. pytest not run under the sandbox.

## ITERATION_011 update (2026-12-18, branch `feat/shoring-fos`)
- Status **IMPLEMENTING -> VERIFYING**: OpenSeesPy beam model, Factor of Safety (bending, shear, prop, bearing), greedy prop search, `/api/structure/{sid}/shore`, UI button and prop overlay. See `docs/architecture/STABILITY_ENGINE.md`.
- Short independent security review (SEC-063..072) and QA pass (QA-055..062) done; the High findings were design errors (wrong span axis, rescuer worst position, props credited with dead load, rescuer spread over the width) and are fixed. **Fixes not independently re-reviewed.**
- Honest state: the generated cases have strong reinforced elements, so the staged roof needs no props (shear governs, large Factor). Shoring matters only for light long beams; the live test scenario is unknown. Walls, connections and ground are not checked; strengths and prop values are unreviewed. Open: SEC-065 (partly), QA-061.
- Verified at this commit: 408 pytest, 92 Vitest, 20 Playwright (4 skipped screenshot specs), ruff and tsc clean; Vitest and Playwright also pass under the outbound-deny sandbox profile. pytest not run under the sandbox.

## ITERATION_013 update (2026-12-18, branch `feat/tactical-ui-eval-report`)
- Status **VERIFYING**: Commander tab (staged PRELIMINARY then REFINED, evidence beside each result, limitations list from one shared source), `EVAL_REPORT.md` generated from result files (`scripts/eval_part_b.py`, `scripts/make_eval_report.py`), `DEMO_SCRIPT.md` with an end-to-end Playwright test.
- Short security (SEC-073..078) and QA (QA-063..067) passes done; fixes applied, **not re-reviewed**.
- Honest state: keystone F1 = 1.0 (n = 218 elements, 25 scenes) is agreement with the generator's own truth, not field performance. Fast mode is staged, not faster. Victim position is the scene's, not Part A's estimate. First-viewer readability check not run. CNN (010) and sentinel (012) not built.
- Verified at this commit: 416 pytest, 95 Vitest, 23 Playwright (4 skipped screenshot specs), ruff and tsc clean; Vitest and Playwright also pass under the outbound-deny sandbox profile (pytest not run under it).

## ITERATION_010 update (2026-12-19, branch `feat/cnn-perception`)
Photo to suggested feature-sheet values, in the Structure tab. NumPy CNN (trained with torch on CODEBRIM concrete-bridge photos plus simulated patches), quality gate, whole-photo presence rule, `/api/structure/{sid}/perceive`, accept buttons that write an AI-tagged value through the existing sheet route. Measured on 149 held-out CODEBRIM photos: spalling precision 0.76, exposed rebar 0.80, corrosion 0.78 (recall 0.72, 0.64, 0.84). Cracks and efflorescence are never suggested (cracks: tile recall 0.01); "not seen" is never turned into "none"; material is never filled (the simulated-only material head called real concrete steel 25% of the time). Not validated on collapsed buildings. Calibration did not lower the defect head's error (already about 0.007). Branch pushed; **no PR opened; not marked COMPLETED** (review fixes not independently re-reviewed). Weights and data are git-ignored (non-commercial licence): regenerate with `scripts/extract_codebrim.py` and `scripts/train_perception.py`.

## ITERATION_014 update (2026-12-19, branch `feat/photo-overlay`)
The Structure tab now shows the uploaded photo with the evidence drawn on it: tiles behind each spalling, rebar or corrosion suggestion, in colour plus pattern plus outline, with legend, hover/keyboard tile details, a text list, click-a-row to isolate a class, and the always-visible caveat that unshaded does not mean undamaged. Measured on held-out photos: drawn tiles overlap an annotated defect of that class 0.74, 0.81, 0.69 of the time (rough proxy: coarse boxes, bridge photos only). Only 21% to 34% of annotated tiles are drawn. Not validated on collapsed buildings. Status: implemented, tests pass; **review in progress, not marked COMPLETED**.

Status note (2026-12-19): the review fixes (SEC-087..090, QA-073, QA-075) were committed without a final full regression, at the developer's request to skip testing. Last verified: overlay tests (38) pass after the QA-073 fix; the full pytest run was stopped; Playwright full and offline runs passed before the fixes except one commander test that failed only under load and passed alone on an idle machine. Not re-reviewed independently.

## ITERATION_015 update (2026-12-19, branch `feat/route-tradeoff`)
Route risk and time per route, safest/fastest labels, not-beaten marks, trade-off sentence, chart and table on the Commander screen; speeds are assumptions (D-029). Pushed, not merged, status IMPLEMENTING/VERIFYING: security review done (SEC-091..100, Medium fixed), QA pass and final full test runs outstanding (see TEST_REPORT). Live demo on the staged cavity shows a tie on both numbers.
