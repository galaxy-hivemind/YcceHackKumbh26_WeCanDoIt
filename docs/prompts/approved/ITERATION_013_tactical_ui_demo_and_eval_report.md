---
iteration: 013
title: Tactical UI, fast mode, demo script and EVAL_REPORT.md
status: IMPLEMENTING
created: 2026-12-18
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_007, ITERATION_008, ITERATION_009 (and 010, 011, 012 if done)
---

# ITERATION_013 - One screen for the rescue commander, and the evaluation report (Part B)

## 1. Problem
Part B features need one readable screen, a demo that runs offline in about three minutes, and the report the rubric names: `EVAL_REPORT.md` (3-D localization error, false-alarm rate, keystone F1, post-shoring FoS).

## 2. Functional requirements
FR-1 **Tactical view**: the scene with red/amber/green, the removal ranking, the route ranking and the victim position on one screen; every colour has a text label; confidence shown beside every result.
FR-2 **Fast mode**: a first answer from the sheet and a coarse solve in about one minute, refined after (Monte Carlo runs and detail increase over time); shows 'preliminary'.
FR-3 **Demo script** (`docs/development/DEMO_SCRIPT.md`): staged cavity images, sheet filled (CNN if 010 is done), keystone map, removal ranking, routes to Part A's victim, shoring and FoS (if 011), sentinel alert (if 012); each step says what is simulated.
FR-4 **EVAL_REPORT.md** at the repo root, generated from the recorded result files (never typed by hand): Part A localization error and false-alarm rates (from `EVALUATION.md` data), Part B keystone precision/recall/F1 with n, post-shoring FoS table with its assumptions, and an explicit list of what was **not** measured. Targets are shown as targets.
FR-5 **Limitations page** in the UI and the report (hidden damage, domain gap, simulated data, unreviewed capacity factors).
FR-6 Docs: `CODEBASE_GUIDE.md`, `Project_Status.md`, `TEST_REPORT.md`; screenshots under `docs/quality/screens/`.

## 3. Out of scope
New algorithms; hardware. Real-site validation; certifying anything for life-safety use; hardware or live drones; changes to `src/subsurface/localization/` and `signal/` (Part A) except reading its result.

## 4. Tests
Playwright runs the whole demo script offline under the network-deny sandbox; report-generation test checks every number in `EVAL_REPORT.md` against its source JSON; no wording that claims 'safe' or 'confirmed' (grep test); fast mode returns within its stated time on the staged scene.

## 5. Acceptance criteria
1. The demo script completes offline without errors.
2. Every figure in `EVAL_REPORT.md` traces to a result file; unmeasured items say 'not measured'.
3. All earlier tests pass; independent security and QA passes; informal first-viewer readability check recorded honestly.

## 6. Questions for the developers (defaults if unanswered)
- Q1: Demo length: three minutes? Default: yes.
- Q2: Decision-support only: every screen says so, uses 'lower risk' never 'safe', and shows that results come from simulated rubble.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_013`.
- 2026-12-18: APPROVED by the developer (exact command typed); implementation started on branch feat/tactical-ui-eval-report.
