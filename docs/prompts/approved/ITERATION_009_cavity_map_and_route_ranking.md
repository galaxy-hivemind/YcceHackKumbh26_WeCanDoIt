---
iteration: 009
title: Cavity map and ranked safe routes to the victim
status: IMPLEMENTING
created: 2026-12-18
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_007, ITERATION_008
---

# ITERATION_009 - Rank the routes a rescuer can take to the victim (Part B)

## 1. Problem
Even with keystones known, the rescuer needs paths through the voids to the victim, ranked by safety, with clearance for a person and a way back.

## 2. Objective
From the scene's cavity, build a 3-D occupancy grid, find candidate routes to the victim zone, and rank them on structural exposure, clearance, length and retreat-ability, with reasons.

## 3. Functional requirements
FR-1 **Occupancy grid** from the scene (voxels, default 0.1 m, size cap), marking blocks, void and ground. For the **demo**: a staged cavity scene plus **synthetic 'drone-shot' images with a matching depth buffer** that we render ourselves; the map is built from the scene/depth, and the UI says so. **Building a 3-D map from ordinary photos is not claimed.**
FR-2 **Victim target** from Part A (estimate and 90% region) or typed; the goal is the nearest reachable point of that zone; depth uncertainty widens the zone.
FR-3 **Route search**: hand-written A* on the grid (no extra package) with 26-connectivity and a clearance rule (default: minimum cross-section for a crawling rescuer, configurable and shown), producing up to K distinct routes (default 5).
FR-4 **Route score** = weighted: structural exposure (red/amber elements within a margin, from 008, weighted by their Monte Carlo share), narrowest clearance, length/time, number of elements that must be removed, and **retreat check** (can a rescuer back out: continuous clearance both ways). Weights shown and adjustable, defaults documented. Low-confidence inputs raise exposure (conservative).
FR-5 **Output**: ranked routes, each with a one-sentence reason, the worst point on the route, and an overlay in the UI (route lines on the plan and a 3-D view), plus 'no safe route found' as a valid, honest answer.
FR-6 Edge cases: victim inside blocked region, disconnected void, goal below the grid, grid too large (typed error).

## 4. Out of scope
Photo-to-3-D reconstruction, live drone flight, moving obstacles. Real-site validation; certifying anything for life-safety use; hardware or live drones; changes to `src/subsurface/localization/` and `signal/` (Part A) except reading its result.

## 5. Tests
A* on hand-made grids with known shortest paths (exact length), clearance rule (a 0.4 m gap is rejected for a 0.6 m limit, accepted for 0.3 m), K distinct routes are distinct, routes never pass through occupied voxels, retreat check fails on a one-way pinch, exposure score rises when a red block is moved next to a route, 'no route' case, size caps, determinism; Playwright on the staged cavity: the top route avoids the red keystone and the second-ranked route is worse on the stated score; offline run.

## 6. Acceptance criteria
1. Known-answer path tests pass exactly.
2. On the staged cavity the top route avoids all red elements and meets the clearance rule.
3. Each route has a reason; 'no safe route' is shown when true.
4. All earlier tests pass; security and QA passes; offline run.

## 7. Questions for the developers (defaults if unanswered)
- Q1: Minimum clearance for a rescuer? Default: 0.6 m wide, 0.5 m high (crawl), adjustable. (An assumption; not from a protocol.)
- Q2: Demo images: we render synthetic ones (default) or you supply recorded photos?
- Q3: Decision-support only: every screen says so, uses 'lower risk' never 'safe', and shows that results come from simulated rubble.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_009`.
- 2026-12-18: developer typed `APPROVE ITERATION_009`; file unchanged since 498149b. Status IMPLEMENTING.

## Amendment 2026-12-18 (append-only, recorded at implementation)
- Endpoint is `POST /api/structure/{sid}/routes` (runs the keystone analysis first, or reuses the cached one).
- **Deferred:** the synthetic drone-shot images with a depth buffer (FR-1 demo part) and the "elements that must be removed" term of FR-4: routes use existing void only. The map is built from the scene model; the UI and notice say so.
- Exposure verdict is strict: any exposure above 0 means no lower-risk route (QA-048). Victim inside a block gives `no_route` (QA-049).
- Q1 default clearance 0.6 m x 0.5 m (retreat 0.8 m) used; Q2 no demo images yet; Q3 wording rules applied.
