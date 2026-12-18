---
iteration: 012
title: Re-assessment after each removal and simulated sentinel (early-warning) mode
status: DRAFT
created: 2026-12-18
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_008, ITERATION_009
---

# ITERATION_012 - Keep the answer current while digging (Part B)

## 1. Problem
Removing one piece changes the loads on all others, and a crack that is growing is worse than a static one. A one-shot analysis goes stale.

## 2. Objective
After every real removal the scene updates and everything re-ranks; a **simulated** vibration/tilt stream raises an 'evacuate' alert on sudden change or growth trend. No hardware: the stream is generated or replayed from a file.

## 3. Functional requirements
FR-1 **Removal event**: mark an element removed (or added shoring); the scene updates; 008 and 009 re-run; the UI highlights what changed in rank and colour, and keeps a history.
FR-2 **Trend inputs**: repeated sheet values (crack width, tilt, displacement) with timestamps; growth rate computed with a stated minimum number of points; trend 'growing' raises the conservative score.
FR-3 **Sentinel stream**: a replay/generator of simulated accelerometer and tilt channels (reusing the Part A signal conditioning where it fits); detectors: sudden energy rise (creak/crack-like transient), sustained tilt drift, and a combined alert with a plain message 'possible structural movement: stop and withdraw' and a timestamp.
FR-4 **False-alarm control**: thresholds set from a quiet baseline window; digging-equipment vibration is a labelled disturbance case; reported alert rate on quiet and noisy simulated streams.
FR-5 UI: history timeline, alert banner (never auto-dismissed), muted-by-user logged.
FR-6 **Link to Part A**: if the victim estimate changes, routes and ranking update.

## 4. Out of scope
Real sensor drivers or hardware, long-term monitoring, prediction of aftershocks. Real-site validation; certifying anything for life-safety use; hardware or live drones; changes to `src/subsurface/localization/` and `signal/` (Part A) except reading its result.

## 5. Tests
Removal changes the downstream ranking in a hand-built case exactly as expected; history is complete and ordered; trend slope on known data; alert on an injected transient within a stated latency; no alert on N minutes of simulated quiet and digging noise (count and n reported, with the interval); alert cannot be silently dismissed; offline run.

## 6. Acceptance criteria
1. A scripted removal sequence changes rankings as expected.
2. The sentinel alerts on injected events and the false-alarm count on quiet streams is reported with n.
3. All earlier tests pass; independent security and QA passes; offline run.

## 7. Questions for the developers (defaults if unanswered)
- Q1: Alert thresholds: use the quiet-baseline rule? Default: yes.
- Q2: Decision-support only: every screen says so, uses 'lower risk' never 'safe', and shows that results come from simulated rubble.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_012`.
