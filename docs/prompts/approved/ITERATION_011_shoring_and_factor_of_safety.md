---
iteration: 011
title: Shoring placement and Factor of Safety under a 200 kg rescuer load
status: IMPLEMENTING
created: 2026-12-18
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_008
---

# ITERATION_011 - Shore it, then show the Factor of Safety (Part B)

## 1. Problem
The live test asks for 'verifying FoS >= 2.0 after shoring under a 200 kg rescuer load'. We need a transparent calculation, not just a number.

## 2. Objective
Suggest shoring (props / pins) for a chosen element or span, compute the Factor of Safety with OpenSeesPy (installed) before and after, and show the assumptions. If 2.0 cannot be reached, say so.

## 3. Functional requirements
FR-1 **Model builder**: turn a beam/slab/column span from the scene into an OpenSeesPy elastic beam-column model (material properties from the sheet's material with damage-reduced stiffness and capacity), supports, and loads (self-weight, debris load, **200 kg rescuer point load**, optional aftershock lateral load as a percentage of weight, configurable and shown).
FR-2 **Factor of Safety** definition stated in the UI: FoS = capacity / demand for the governing check (bending, shear, and prop buckling), with the governing check named. Capacities use documented, conservative assumptions (not a design code; marked 'unreviewed by an engineer').
FR-3 **Shoring suggestion**: candidate prop positions along the span (default spacing search), each prop has a stated capacity and buckling check; greedy/search picks the fewest props reaching FoS >= 2.0, or reports the best achievable and that the target was missed.
FR-4 **Before/after**: show FoS before shoring, after shoring, the governing check, deflection, and the effect of +/- 20% on material strength (range).
FR-5 **Overlay and report**: pins drawn on the scene; a plain-language summary; all inputs listed.
FR-6 API (`/api/structure/shore`), UI panel, docs.

## 4. Out of scope
Full building models, dynamic analysis, connection design, soil bearing. Real-site validation; certifying anything for life-safety use; hardware or live drones; changes to `src/subsurface/localization/` and `signal/` (Part A) except reading its result.

## 5. Tests
Cantilever and simply supported beam deflection and bending moment against closed-form values (tight tolerance); a prop's Euler buckling load against the formula; adding a prop never lowers FoS (monotonicity); a span that cannot reach 2.0 reports the miss; the 200 kg load changes demand by the expected amount; determinism; input caps; offline run.

## 6. Acceptance criteria
1. The closed-form checks pass.
2. For the staged scenario the tool reports FoS before and after with the governing check; whether 2.0 is reached is stated as measured, not assumed.
3. All earlier tests pass; independent security and QA passes; offline run.

## 7. Questions for the developers (defaults if unanswered)
- Q1: Which load cases beyond 200 kg (aftershock percentage)? Default: 10% of weight lateral, shown.
- Q2: Prop type and capacity? Default: generic adjustable steel prop with a stated assumed capacity; replace with your real equipment values if known.
- Q3: Decision-support only: every screen says so, uses 'lower risk' never 'safe', and shows that results come from simulated rubble.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_011`.
- 2026-12-18: developer typed `APPROVE ITERATION_011`; file unchanged since 498149b. Status IMPLEMENTING.
