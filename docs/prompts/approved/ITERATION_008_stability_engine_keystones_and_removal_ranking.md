---
iteration: 008
title: Stability engine, keystone map and removal ranking
status: IMPLEMENTING
created: 2026-12-18
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_007
---

# ITERATION_008 - Which pieces are keystones, and which is safest to remove now (Part B)

## 1. Problem
Rescuers must avoid the pieces whose removal can trigger a secondary collapse, and need to know which piece can be removed first. This must come from **real mechanics**, not a black box (rubric: real computational mechanics, defect-degraded capacity).

## 2. Design decisions (stated so they can be challenged)
- **Rubble blocks:** a rigid-block **limit-equilibrium** solver: for a set of rigid convex blocks with frictional contacts (Coulomb cone, linearised), solve a linear program (SciPy) for contact forces that balance gravity plus an external load. Output: feasible or not, and the **load factor** (margin) before equilibrium is lost. This is a known method for masonry and block structures; it is a static analysis, not a dynamic simulation.
- **No PyBullet.** It is not installed; installing it needs permission and is not needed for this method. 
- **Displacement after removal:** a **conservative kinematic estimate**: when removing block X makes some blocks lose equilibrium, each such block's potential movement is bounded by the geometric distance it can fall or slide before reaching another support. If that bound is above 5 cm (the rubric's threshold), X is marked a keystone. This is a screening estimate, **not** a measured displacement. It will be labelled so.
- **Damage-degraded capacity:** friction and tensile/shear capacity are reduced by factors derived from the feature sheet (crack width and pattern, spalling, corrosion, moisture, heat). **These factors are engineering assumptions, chosen conservatively, not from a code, and need review by a civil engineer.** Stored in one table with a rationale per row.
- **Uncertainty:** friction, cohesion and the damage factors are sampled (Monte Carlo, default 200 runs, seeded). A block is red if it is a keystone in at least 20% of runs (threshold configurable), amber if 5-20%, green otherwise. The share of runs is shown, not hidden.

## 3. Functional requirements
FR-1 Solver (`structure/equilibrium.py`): contact detection between convex blocks, friction-cone constraints, gravity and an optional extra load, LP via SciPy; returns margin and the set of unsupported blocks. Time limit and size cap; infeasible or failed solves are reported, never guessed.
FR-2 Removal analysis (`structure/removal.py`): for each removable element, re-solve without it; compute the kinematic bound and the load-path criticality (supported mass above it, redundancy of its load paths).
FR-3 Keystone map and **removal ranking**: score = f(criticality, damage, trend, uncertainty share, effort (mass), benefit toward the victim from ITERATION_009 when available). Each ranked item has a plain-language reason and the three numbers that drove it. Items with low-confidence inputs are ranked **more conservatively** and flagged.
FR-4 **What-if**: remove a chosen element virtually and show which elements change status.
FR-5 **Sensitivity**: show how the ranking changes when uncertain inputs vary (top-3 stability).
FR-6 API (`/api/structure/analyze`, `/api/structure/whatif`) and a UI view: scene coloured red/amber/green, ranking panel with reasons, what-if control, confidence shown everywhere.
FR-7 **Wording**: 'lower risk to remove first', never 'safe'. The banner says: screening estimate on simulated or entered data; not an engineering approval.

## 4. Out of scope
Routes (009), CNN (010), shoring/FoS (011), dynamic collapse simulation, fracture of blocks, fluid loads. Real-site validation; certifying anything for life-safety use; hardware or live drones; changes to `src/subsurface/localization/` and `signal/` (Part A) except reading its result.

## 5. Tests (ground truth is by construction or analytic, and its circularity is recorded)
- **Analytic checks:** a block on an incline slides exactly when tan(angle) > friction coefficient (margin matches to numerical tolerance); two stacked blocks; a lintel on two columns (removing a column fails, removing nothing passes); a semicircular **arch**: with a friction value that keeps it standing, removing the crown keystone makes it fail.
- **Designated keystones** from the generator (007) are found: report precision, recall and F1 **with n and a note that scenes and solver share assumptions** (a best case).
- Monotonicity: more damage never makes a block rank safer; lower confidence never ranks a block safer.
- Determinism: same seed, same result; solver refuses oversized scenes; infeasible solves reported.
- Mutation re-check on the margin formula, the 5 cm rule, and the ranking weights.
- Playwright: load the arch case, the crown is red, the what-if on it shows collapse; offline run.

## 6. Acceptance criteria
1. All analytic checks pass within stated tolerances.
2. On the generator's designated cases the keystone F1 is reported honestly with n (no target is claimed before it is measured).
3. Every ranked item shows its reason and uncertainty share.
4. ruff, typecheck, build and earlier tests pass; independent security and QA passes done; offline run done.

## 7. Questions for the developers (defaults if unanswered)
- Q1: Accept our own rigid-block solver instead of PyBullet/Rapier3D? Default: yes. Say so if the rubric wording requires a named engine.
- Q2: Red threshold 20% of Monte Carlo runs? Default: yes.
- Q3: Can a civil-engineering contact review the damage-factor table? Default: not available; table marked 'unreviewed'.
- Q4: Decision-support only: every screen says so, uses 'lower risk' never 'safe', and shows that results come from simulated rubble.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_008`.
- 2026-12-18: developer typed `APPROVE ITERATION_008` (hook confirmed the exact phrase); file re-read from disk, unchanged since commit 498149b; moved to approved/. Defaults used for Q1-Q4. Branch stacked on feat/structure-scene-sheet because PR #7 (ITERATION_007) is not merged yet.

## Amendment 2026-12-18 (append-only, recorded at implementation)
- No cohesion or tension is modelled (D-018); damage acts on friction only.
- Endpoints are `POST /api/structure/{sid}/analyze` and `/{sid}/whatif`, not `/api/structure/analyze`.
- Keystone movement bound: unknown is treated as 5 cm or more (D-020). Monte Carlo is a lookup on a friction grid (D-019); where the intact scene fails every element is flagged.
- What-if friction limited to 0.05 to 0.8; analysis cap 60 elements, practical limit about 24 to 30 (QA-044).
- 007 generator corrected (lean-to slab direction, wall 1 m thick).
- Review fixes: SEC-050..058, QA-040 (flattest contact plane). Open: QA-041..044, QA-047.
