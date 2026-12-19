# Stability engine (Part B, ITERATION_008)

**Screening estimate on simulated or entered data. Decision support only; not an engineering approval; says nothing about hidden damage.** Wording rule: "lower risk to remove first", never "safe".

## What it answers
1. Which elements are **keystones**: removing them makes other elements lose static equilibrium (red = keystone in at least 20 % of runs, amber 5-20 %, green below 5 %).
2. In what order to remove elements, lowest risk first (a ranking with a reason and the numbers behind it).
3. What happens if a chosen element is removed (what-if) and whether the ranking survives other assumptions (sensitivity).

## Method (files in `src/subsurface/structure/`)
- `equilibrium.py`: rigid convex blocks, dry Coulomb friction, **no tension and no cohesion**. Contact patches come from the intersection of the two blocks grown by 2 cm; the contact normal is the face plane that separates the blocks. Each contact point carries force generators `beta * (n + mu * d_k)`, `beta >= 0`, with 8 tangent directions 45 degrees apart (linearised cone: exact on the tangent axes, at worst cos 22.5 degrees = 0.924 of mu in between). A linear programme (SciPy HiGHS) balances force and moment of every standing block under gravity and an optional horizontal load.
  - `residuals` / `admissible`: minimum unbalanced force and moment per block (L1 slack LP). Admissible = all residuals below 1e-5 of the block's weight.
  - `standing_set`: drop blocks with residual, repeat, then **repair** (re-add dropped blocks, singly and as connected groups, while the set stays admissible). Admissible sets are closed under union, so the largest one is unique; the repair step makes the result maximal (tested).
  - `margin`: largest horizontal load factor (fraction of own weight) resisted in +-x and +-y, the minimum of the four.
- `removal.py`: for each element, `standing_set` without it. Fallen = blocks standing before and not after. **Movement potential** = the free vertical drop of the fallen blocks to the next surface below; if a falling block currently rests on something the bound is *unknown* and is treated as 5 cm or more. **Keystone (screening rule)** = at least one block falls and (movement unknown or at least 5 cm). This is not a measured displacement and not a dynamic simulation.
- `damage.py`: friction multiplier from the feature sheet (one table, rationale per row, status **unreviewed**), base friction 0.45-0.75, Monte Carlo over `runs` (default 200, seeded). Random numbers are drawn in a fixed order (common random numbers), so more damage, or lower confidence in an AI value, can only lower friction for the same seed.
- Monte Carlo is evaluated by lookup: every removal is solved at the friction grid points (0.05 steps) that some run falls on; each run takes the nearest grid value **below** its friction (conservative). In runs where the **intact** structure already loses blocks, every element counts as a keystone.
- Ranking score (lower = remove earlier): `1.0 * share_keystone + 0.5 * fallen_mass_fraction + 0.3 * reserve_lost + 0.05 * relative_mass`. A certain keystone always ranks after a certain non-keystone. Victim benefit (ITERATION_009) and trend are not yet terms (trend acts through the damage table).

## Verified against closed-form answers (tests/test_structure_equilibrium.py)
- Flat block margin = min(mu, b/h) (sliding or tipping) for five geometries.
- Block on an incline stands iff tan(theta) <= mu (flips between theta = atan(mu) -+ 0.3 degrees for four friction values).
- Stacked blocks: stand with the centre of mass inside the edge, fall outside it. Lintel and arch behave as expected.

## Measured agreement with the generator's designated truth
141 critical and 122 non-critical elements over 30 generated scenes (5 cases x 6 seeds): precision 1.0, recall 1.0, F1 1.0 (0 false positives, 0 false negatives). **This is a best case**: the scenes and the solver share the same simplifications (rigid blocks, dry friction, no tension), and the flat-case truth uses a rest model written by the same developers. It shows the solver is consistent with those assumptions; it says nothing about real rubble. The fast regression (9 scenes, 70 elements) is in `tests/test_structure_removal.py`.

## Found by the solver in the 007 generator
The `lean_to_slab` scene of ITERATION_007 leaned **away** from the wall and had a 0.5 m wall that tips under the slab's push; neither was visible until a solver ran. Fixed (slab leans onto the wall, wall 1 m thick). The 007 truth was never verified by a solver, so this correction is recorded here.

## Limits (state these to judges)
1. Rigid convex blocks; no block fracture, no dynamics, no impact, no vibration, no water load.
2. No tension, no cohesion: pessimistic for mortared masonry and reinforced elements, reasonable for loose rubble. Beams, slabs, props and reinforced-concrete behaviour (OpenSees) come in ITERATION_011.
3. One friction coefficient for the whole scene; damage factors are global (the sheet has one set of values per structure).
4. Damage factors are developer assumptions, **not reviewed by a civil engineer**, and not from a code.
5. The CNN (ITERATION_010) does not exist yet: all sheet values are manual.
6. Edge-on-edge contacts are not modelled (missing support is conservative); the count of skipped contacts is reported.
7. Friction cone linearisation: up to 7.6 % pessimistic between the axes.
8. Analysis is limited to 60 elements and a 90 s time budget.
9. All results come from simulated scenes. Nothing here has been validated on a real collapse.

# Cavity map and routes (ITERATION_009, `src/subsurface/structure/routes.py`)
Screening estimate on simulated or entered scenes. "Lower risk", never "safe".
- **Grid:** voxels (default 0.1 m, at most 400k cells) over the cavity box; occupied = inside a block or below the ground. Entries = free boundary cells on the four lateral faces whose outside neighbour is free.
- **Walkable:** floor directly below, headroom at least 0.5 m, free width at least 0.6 m across the direction of travel (assumed crawl clearance, adjustable). Width is measured in whole voxels (up to one voxel optimistic, QA-050).
- **Search:** hand-written A* from the victim zone (cells within a radius, with line of sight to the victim) outward to any entry, 26-connectivity, cost = length x (1 + 8 x exposure + earlier-route penalty); heuristic = distance to the nearest lateral face (admissible). Known-answer lengths verified by hand (0.9, 1.9414, 2.1071 m).
- **Exposure:** per cell, max over elements of p_keystone (from the ITERATION_008 analysis) x max(0, 1 - distance/0.4 m); x1.25 when AI inputs are low-confidence. A route is `lower_risk_route` only if exposure is 0 everywhere, a casualty can be backed out (width at least 0.8 m), and it exists.
- **Score** (lower is better): 0.5 exposure + 0.2 clearance + 0.15 length + 0.15 retreat; weights adjustable and normalised. All constants are developer assumptions.
- **Not built:** photo-to-3-D mapping, synthetic drone-shot depth images, removing blocks to dig a route. Routes use existing void only.

# Shoring and Factor of Safety (ITERATION_011, `src/subsurface/structure/shoring.py`)
Screening estimate on simulated or entered scenes. **Beam only.** Not an engineering approval.
- **Model:** a box-like element (not tilted) is a one-way beam along the axis where the supports under it are spread apart (at least two needed; no cantilevers). A 1 m wide strip is analysed, so the 200 kg rescuer is not spread over a wide slab. OpenSeesPy `elasticBeamColumn` (3-D), checked against closed forms (simply supported UDL and point load, cantilever, two-span prop reaction) to 1e-6.
- **Loads:** self weight and everything resting on the beam (also what rests on those), a rescuer point load placed at the worst of many positions, a lateral aftershock load (default 10 % of the dead load, adjustable).
- **Stages:** dead load first on the supports; props installed snug at their current deflection; then the rescuer and aftershock loads. Props therefore carry only the later loads and cannot undo existing overstress. A prop or wall that would have to pull the beam down is left out (unilateral contact).
- **Factor of Safety** = capacity / demand for the governing check: bending (vertical and lateral, linear interaction), shear (1.5 V / A), prop (Euler or yield with a 0.5 knock-down), bearing under each support. Each check is taken at its own worst rescuer position.
- **Prop search:** greedy over candidate positions (0.2 to 0.8 of each span); stops at the target (default 2.0) or when nothing improves. May not be optimal.
- **Damage:** the feature sheet lowers strength and stiffness through `STRENGTH_TABLE` (product, floored at 0.3); material strengths, prop values and loads are **unreviewed assumptions**.
- **Not checked:** wall stability, connections, punching, ground, dynamics, load spreading, load from storeys beyond what rests on the beam. The `+-20 %` range is a sensitivity of the beam strength only.
- **Honest result for the staged scene:** the roof slab (reinforced concrete) comes out with a large Factor (shear governs) and no props are suggested. The demo of shoring needs a light, long beam; see QA-062.

## Route time and trade-off (ITERATION_015, `src/subsurface/structure/routes.py`)
- **Risk (0 to 1, lower is better):** (w_exposure x exposure + w_clearance x clearance + w_retreat x retreat) / (their sum), the same terms and normalised weights as the combined score, without the length term. If a request puts all weight on length, the default weights are used for these three terms and `settings.risk_weights_source` says so.
- **Time:** per step, regime `squeeze` if the cross width is under the width limit + 0.15 m or the headroom under the height limit + 0.15 m; `upright` if headroom >= 1.5 m and width >= 0.8 m; otherwise `crawl`. Speeds 0.6 / 0.3 / 0.1 m/s (assumed). Nominal = 30 s + sum(length / speed); low and high use all speeds x 1.3 and x 0.7. Minutes are rounded to 0.5, halves up. Time is to the edge of the victim zone; digging, shoring, extraction, backing out and rest are not included.
- **Ranks, labels, dominance:** `annotate_tradeoff` compares the reported values only. Competition ranking per axis; `safest` and `fastest` go to one route each (none if every route ties on that axis); a route is `dominated` if another is no worse on both and strictly better on one. At least one route is never dominated. The server also composes the one-sentence trade-off; the client only displays it.
- **Optional input:** `speeds_m_s` (keys upright, crawl, squeeze; 0.02 to 2.0 m/s; squeeze <= crawl <= upright) for sensitivity runs; the UI does not send it.
- **Not claimed:** real rescuer speeds, that the search finds the fastest or the lowest-risk route (it minimises exposure-weighted length), risk as a probability. Validation of the arithmetic and invariants: `docs/quality/ROUTE_TRADEOFF_REPORT.md`.
