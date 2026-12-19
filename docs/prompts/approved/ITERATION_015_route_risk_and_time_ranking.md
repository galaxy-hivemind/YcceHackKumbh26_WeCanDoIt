---
iteration: 015
title: Route ranking by estimated risk and by estimated time to the victim (Part B)
status: IMPLEMENTING
created: 2026-12-19
author: unconfirmed
prd: Part B (structural assessment)
depends_on: ITERATION_009 (routes), ITERATION_013 (Commander screen), ITERATION_008 (keystone shares); all present on `main` at drafting
---

# ITERATION_015 - Show, for each route to the victim, how risky and how long, and which routes no other route beats (Part B)

## 1. Feature objective
On the Commander screen, every route to the victim shows two numbers side by side: an estimated risk (0 to 1, lower is better) and an estimated time to reach the victim zone (minutes, with a range, from clearly labelled assumed crawl speeds). The route with the lowest estimated risk and the fastest route are labelled in text. Routes that no other route beats on both are marked. A small risk-versus-time chart (with a text table equivalent) and one plain sentence state the trade-off. Everything is decision support on simulated or entered scenes: "safest" only means lowest estimated risk among the routes found; it never means safe.

## 2. Existing project context
- Route search and score: `src/subsurface/structure/routes.py`. `find_routes` builds the grid, runs hand-written A* from the victim zone to open entries (cost = length x (1 + 8 x exposure + earlier-route penalty)), returns up to K distinct routes (`MAX_ROUTES = 10`), sorts by `(score, length_m)` and sets `rank`. `_score` uses `DEFAULT_WEIGHTS = {exposure .5, clearance .2, length .15, retreat .15}` (normalised by `_normalise_weights`) with terms: exposure = min(1, exposure_m / 1.0), clearance = clip((1.5 x width - min_width) / (0.5 x width)), length = min(1, length_m / 20), retreat = 0 or 1. `_path_stats` already builds per-step lengths, per-step cross widths (`_cross_width`) and per-cell headroom (`f.head`), but keeps only totals and minima, and `find_routes` pops `_st` and `_path` from the output. The verdict (`lower_risk_route`, `no_lower_risk_route`, `no_route`) is taken from `routes[0]`: `max_exposure == 0 and retreat_ok`. Early `no_route` returns reuse `base` (which holds `settings`, `victim_m`, `notice`). Constants (clearance 0.6 x 0.5 m, retreat 0.8 m, margin 0.4 m, weights) are documented developer assumptions. Search time budget `TIME_BUDGET_S = 20`.
- Endpoint: `src/subsurface/api/structure.py`: `RoutesRequest` (`extra="forbid"`, strict types, bounds), `route_structure` (analysis cache, `_analysis_slot` gives 503 `BUSY`). Typed errors (`E.SubSurfaceError`) become 422 `{code, message}` in `src/subsurface/api/app.py`; pydantic errors become 422 `{detail:[loc,msg,type]}` without echoing input.
- Frontend: `frontend/src/commander.ts` (`render`, `run`; staged PRELIMINARY at `FAST_RUNS = 20`, then REFINED at `REFINED_RUNS = 200`; calls `api.structRoutes(..., { k: 3 })`; stale-run guard `runId`); `frontend/src/structure.ts` (`routeRows(r, n = 3)`, `ROUTE_COLOURS`, `routeSummary`); `frontend/src/structureui.ts` (`drawPlan`, shared with the Structure tab, colours routes by `rank`, writes the rank at the route entry); `frontend/src/api.ts` (`RouteOut`, `Routes`, `structRoutes`); `frontend/src/text.ts` (`esc`); `frontend/index.html` (Commander markup `cmd-routes`, `cmd-route-msg`, `cmd-plan`; CSS `.badge`, `.sr-only`, `.mut`; CSP allows only same origin).
- Tests that must keep passing unchanged: `tests/test_structure_routes.py` (helpers `_tunnel`, `_box`; whole-dict determinism check; `test_wording_never_says_safe`; an all-weight-on-length call), `frontend/tests/structure.test.ts` (`routeRows` is called there with minimal route objects that have none of the new fields), `frontend/e2e/structure.spec.ts` commander tests (regex forbids "is/are/be/deemed/certified/confirmed safe"), `frontend/e2e/demo.spec.ts` (`cmd-limit` count 9), `tests/test_eval_report.py` (pins the shared limitation ids and the generated `EVAL_REPORT.md`).
- Generator facts (read from `src/subsurface/structure/generator.py`): `staged_cavity` is the only one of the six cases with a designed `cavity` (x -1..1, y -2..2, 2 m high) and `victim_m` (centre). The other five have neither; `find_routes` then needs an explicit victim and uses the element bounding box. Expectation to verify, not a result: in the staged cavity every step is wide and tall, routes are a few metres, so travel time may be only seconds.
- Docs: `docs/architecture/STABILITY_ENGINE.md` (section "Cavity map and routes"), `docs/development/DECISIONS.md` (next free number D-029), `docs/development/DEMO_SCRIPT.md`, `docs/learning/CODEBASE_GUIDE.md` (ITERATION_009 section).
- Time estimate, risk axis, safety/time ranks, labels, dominance, trade-off chart: none yet. No measured rescuer speed exists in the files read; all speeds below are assumptions.

## 3. Functional requirements
FR-1 **Risk axis (additive).** `risk = (w_e x exposure + w_c x clearance + w_r x retreat) / (w_e + w_c + w_r)`, using the same unrounded terms and the same normalised weights (`settings.weights`) as `_score`, with the length term excluded so length is not counted twice. Range 0 to 1, reported to 2 decimals (half up). It is an index, not a probability. If `w_e + w_c + w_r == 0` (all weight on length), use the default weights for these three terms and say so in `settings.risk_weights_source`. Worked example (default weights, terms exposure 0.5, clearance 0.25, retreat 1): (0.25 + 0.05 + 0.15) / 0.85 = 0.5294, reported 0.53; changing the length term does not change it.

FR-2 **Time model.** For each step of the route in travel order (entry to victim zone) take step length L (3-D), cross width C (`_cross_width` of the step) and headroom H (`f.head` of the step's target cell). Regime, first match: **squeeze** if C < width_limit + 0.15 or H < height_limit + 0.15 (limits are the request's `width_m`, `height_m`; 1e-9 tolerance as in `walkable`); **upright** if H >= 1.5 and C >= 0.8; otherwise **crawl**. Speeds (m/s): upright 0.6, crawl 0.3, squeeze 0.1. `travel_s = sum(L / speed)`; `nominal_s = 30 + travel_s` (fixed entry/set-up allowance); `low` uses all speeds x 1.30, `high` all speeds x 0.70 (allowance unchanged). Minutes = seconds / 60, each rounded to the nearest 0.5 min, half up with a 1e-9 guard (`floor(m / 0.5 + 0.5 + 1e-9) x 0.5`). A route with zero steps costs the allowance only. Time is to the edge of the victim zone only (the last <= `zone_radius_m` is not included). It excludes digging, shoring, victim extraction, backing out, rest, assessment pauses, slopes, floor clutter, darkness, dust, aftershock stops. All constants are named in `routes.py`, returned in `settings.time_model`, and labelled "assumption, not from a protocol or measurement". The range is a model sensitivity (speeds +/-30%), not a statistical interval, and says so.

FR-3 **Ranks, labels, dominance** (a pure function `annotate_tradeoff(routes)` over route dicts; keyed by the existing `rank`, independent of list order). Compare only reported values: `risk` (2 dp) and `time_min.nominal` (0.5 min steps); differences below that resolution are ties. `safety_rank` = 1 + number of routes with strictly smaller risk; `time_rank` likewise on nominal time (competition ranking, so ties share a rank). Label `safest` goes to one route, chosen by (risk, time, existing rank); `fastest` by (time, risk, existing rank); a route can carry both. If every route ties on risk there is no `safest` label; if every route ties on time there is no `fastest` label; with a single route `labels` is empty. `dominated` is true when another route is no worse on both axes and strictly better on one (Pareto); `dominated_by` lists the `rank` values of those routes, ascending. Equal-on-both routes do not dominate each other. At least one route is never dominated. `lower_risk` per route = `max_exposure == 0 and retreat_ok` (the verdict's own test). Existing `rank`, `score`, sort order and `verdict` are untouched; the verdict still comes from `routes[0]`.

FR-4 **Response (additive only).** Per route: `risk`, `time_min {low, nominal, high}`, `travel_s` (1 dp), `regime_m {upright, crawl, squeeze}` (metres, 2 dp, evidence for the time), `safety_rank`, `time_rank`, `labels`, `dominated`, `dominated_by`, `lower_risk`. Top level: `tradeoff` (null when no routes) with `text`, `safest_rank`, `fastest_rank`, `not_beaten_ranks`, `ranking_note`, `time_note`. `settings` gains `time_model` and `risk_weights` / `risk_weights_source` (also present on `no_route` responses). Section 8 has the schema. The trade-off sentence is composed on the server (single source of truth, tested in Python); the client displays it.

FR-5 **Optional speed override.** `RoutesRequest.speeds_m_s` (optional dict, keys among `upright`, `crawl`, `squeeze`, each 0.02 to 2.0, strict numbers) merged over the defaults; the merged result must satisfy squeeze <= crawl <= upright. The UI does not send it; it exists for sensitivity runs and developers. Bad input gives a typed 422 whose message does not echo the raw input.

FR-6 **Commander display.** Under "Routes to the victim" (existing list stays, ordered by existing `rank`, `data-testid="cmd-route-row"`, still beginning "Route N:"), each row adds: risk with its meaning ("risk 0.31 on a 0 to 1 scale, lower is lower estimated risk; safety rank 1 of 3"), time ("about 1.5 min, model range 1.0 to 2.0 with assumed speeds; time rank 2 of 3"), the regime lengths as evidence, and text badges (`data-testid="cmd-badge"`, `data-kind`): `SAFEST (lowest estimated risk)`, `FASTEST (lowest estimated time)`, `NOT BEATEN` or `BEATEN by Route N`. A single-route result shows `ONLY ROUTE FOUND` and no comparative badge. If the route carrying `safest` has `lower_risk == false`, its row says why ("still passes within 0.4 m of a possible keystone" and/or "cannot be backed out with a casualty; not a lower-risk route"), and that row contains the phrase "lower risk" or "lower-risk" only inside that exact negated caveat. Badges are words, never colour only.

FR-7 **Chart and table.** A canvas `data-testid="cmd-tradeoff-chart"` (`role="img"`, `aria-label` stating the number of routes, the safest and fastest route and the not-beaten set) plots time (x, minutes, with low to high whiskers) against risk (y, 0 at the bottom); lower-left is better. One labelled point per route ("R2", plus S and F where labelled), colour = the route's existing `ROUTE_COLOURS` entry, marker shape = filled diamond if not beaten, hollow circle if beaten; the not-beaten points are joined by a highlighted line. A text legend sits under it. A real `<table data-testid="cmd-tradeoff-table">` with a caption gives the same data (route, risk, time nominal and range, safety rank, time rank, labels, beaten by). The canvas sets `data-points` (number of plotted routes) and `data-front` (comma list of not-beaten ranks). Text at least 12 px. Redrawn on resize and each stage.

FR-8 **Trade-off sentence** (`data-testid="cmd-tradeoff-text"`), from the server, with the numbers of the routes it names, for example "Route 2 is about 1.5 min faster than Route 1 (about 2.0 against 3.5 min) but its estimated risk is higher (0.53 against 0.12); it passes within 0.4 m of a possible keystone (roof_slab). Route 1 has the lowest estimated risk." Cases: one route; one route both safest and fastest; different routes; all tied on risk; all tied on time ("within 0.5 min, the resolution of this model"); all tied on both. Always followed by "Compared among the N routes found only."

FR-9 **Assumptions panel** (`<details open data-testid="cmd-time-assumptions">`): speeds, thresholds, set-up allowance, range factor, rounding, what is included and excluded, taken from `settings.time_model` and headed "Time model: assumption, not from a protocol or measurement". A note (`cmd-route-note`, from `ranking_note`) states: "'Safest' only means the lowest estimated risk among the routes found; it does not mean safe. 'Fastest' means the lowest estimated time under assumed speeds. 'Not beaten' means no other route found is at least as good on both and better on one. The search minimises exposure-weighted length, so a faster route may exist that was not found." While the stage is PRELIMINARY the screen adds "labels may change after refinement".

FR-10 **Plan consistency.** `drawPlan` keeps its colours and widths (colour follows the route's existing `rank`, the same as list and chart). The label at the route entry gains the words "safest" and/or "fastest" when present (absent fields: unchanged behaviour, so the Structure tab and older responses still work). The Structure tab's route list is not changed.

FR-11 **Validation and report.** `scripts/eval_route_tradeoff.py` writes `docs/quality/eval_route_tradeoff.json` and a generated `docs/quality/ROUTE_TRADEOFF_REPORT.md` (never typed by hand; a test re-reads every number), see section 11.

FR-12 Existing flows unchanged: search, `score`, `rank`, `verdict`, `message`, `notice`, Structure-tab list, the shared limitations list.

## 4. Non-functional requirements
- **Offline.** No CDN, no external fonts or scripts, no network call except same-origin `/api/...`. The chart is plain canvas 2D with no library.
- **Performance targets (targets until measured).** Added server time per request under 5 ms for k <= 10 (the O(path) arithmetic; no second search); added response size under 6 KB for k = 10; chart redraw for 10 routes under 50 ms in a laptop browser. Record the measured numbers.
- **Determinism.** Same inputs give identical JSON (no randomness, fixed rounding, no dependence on dict or list order). The validation script is deterministic.
- **No tuning.** Constants are fixed before any validation run; results are reported as measured, whatever they are.

## 5. Architectural constraints
- Python 3.13, FastAPI, pydantic strict types with `extra="forbid"`; NumPy only; no new package.
- Do not change the search (A* cost, penalties, exposure field), `_score`, `DEFAULT_WEIGHTS`, `rank` semantics, the verdict logic, or any existing response key. New fields are additive.
- Time, risk, ranking and dominance logic are pure functions in `routes.py` (or a small sibling module) with no grid dependence, so hand-built inputs can test them.
- The server is the single source of labels, ranks, dominance and the trade-off text. The client formats and draws; it never recomputes Pareto or labels.
- Frontend: new pure module `frontend/src/tradeoff.ts` (formatting, badge model, chart geometry, no DOM); DOM stays in `commander.ts` and `structureui.ts`. TypeScript types for new fields are optional (`?`) so existing tests and older responses work.
- Constructed test and validation scenes live in one module used by both tests and the script (suggested `src/subsurface/structure/constructed.py`, builders only, not generator cases, not exposed by the API).
- Do not edit `src/subsurface/localization/` or `signal/` (Part A), `limitations.py`, `evalreport.py` or `EVAL_REPORT.md`.
- Record one decision (D-029): the two-axis ranking, the comparison-on-reported-values rule, the labels, and the time model with its assumed constants.

## 6. Affected files and modules
- `src/subsurface/structure/routes.py`: constants, `risk_from_terms`, `step_regime`, `estimate_time`, `annotate_tradeoff`, extra keys from `_path_stats`, `speeds` parameter, `settings.time_model`, `tradeoff` (also on early returns: `tradeoff: None`).
- `src/subsurface/api/structure.py`: `RoutesRequest.speeds_m_s`, pass-through.
- `src/subsurface/structure/constructed.py` (new): two-passage scene and seeded corridor builders.
- `frontend/src/api.ts` (types), `frontend/src/tradeoff.ts` (new), `frontend/src/structure.ts` (`routeRows` extended, tolerant of missing fields), `frontend/src/commander.ts`, `frontend/src/structureui.ts` (`drawPlan` label), `frontend/index.html` (markup, CSS).
- `scripts/eval_route_tradeoff.py` (new); generated `docs/quality/eval_route_tradeoff.json`, `docs/quality/ROUTE_TRADEOFF_REPORT.md`.
- Tests: `tests/test_route_tradeoff.py` (new), `tests/fixtures/routes_golden.json` (new, created from the unmodified code), `tests/fixtures/routes_two_passages.json` (new, response saved from the real endpoint), `frontend/tests/tradeoff.test.ts` (new), `frontend/e2e/tradeoff.spec.ts` (new). No existing test is edited.
- Docs: `CODEBASE_GUIDE.md`, `TEST_REPORT.md`, `Project_Status.md`, `DECISIONS.md`, `DEMO_SCRIPT.md`, `docs/architecture/STABILITY_ENGINE.md`; `SECURITY_AUDIT.md` by the auditor only.

## 7. Implementation approach
1. **Before changing any code.** Create branch `feat/route-tradeoff`. From the unmodified code, write `tests/fixtures/routes_golden.json` holding every existing route key (`rank`, `score`, `terms`, `length_m`, `exposure_m`, `max_exposure`, `min_width_m`, `min_height_m`, `retreat_ok`, `worst_point`, `points`, `reason`) plus `verdict` and `message` for `staged_cavity` seeds 0 to 2 (k = 5) and the `_tunnel` fixtures. Then run a throwaway measurement on those scenes: route length, regime mix and whether all routes tie on time at 0.5 min with the constants above. Record it in `TEST_REPORT.md`. If all staged-cavity routes tie, do not change constants to create a spread; proceed and report it (the trade-off is then demonstrated on constructed scenes, see Blocking question 3).
2. **Pure functions** in `routes.py` as in FR-1 to FR-3; named constants; `_path_stats` also returns `lengths`, `crosses` and per-step `heads` built from the steps only (a one-cell path has zero steps). `find_routes` gets `speeds=None`, validates it (typed `BAD_PARAMETER`, messages that do not echo input), calls the estimators per route, then `annotate_tradeoff`.
3. **API.** Add `speeds_m_s` to `RoutesRequest` (strict numbers, at most 3 entries); nothing else changes.
4. **Constructed scenes.** (a) a two-passage scene: a short passage with a tight, low section against a longer, wider, taller detour, so the fastest route is not the one with the lowest estimated risk by construction (design it with the corridor helpers' geometry, voxel 0.1, under 400,000 cells); (b) seeded random corridors (width, height, lengths, one blocking element) for the script.
5. **Frontend.** Types, `tradeoff.ts` (pure), `routeRows` extended, Commander rendering (every server string through `esc`, label lookup through a fixed whitelist so unknown strings are ignored), chart, table, panels, `drawPlan` label.
6. **Script and report**, then tests, docs, demo steps (section 13).

## 8. Data contracts and interfaces
**Request** `POST /api/structure/{sid}/routes`: existing fields unchanged, plus `speeds_m_s`: optional object, keys `upright | crawl | squeeze`, numbers in m/s, 0.02 to 2.0, merged over defaults, squeeze <= crawl <= upright.

**Per route (new fields):**
```
risk: float 0..1 (2 dp), lower = lower estimated risk; an index, not a probability
time_min: { low, nominal, high }   # minutes, multiples of 0.5, low <= nominal <= high
travel_s: float                    # nominal seconds of movement, excludes the 30 s allowance
regime_m: { upright, crawl, squeeze }   # metres per regime, sums to length_m within 0.05
safety_rank: int >= 1, time_rank: int >= 1   # competition ranking; ties share a rank
labels: [] | ["safest"] | ["fastest"] | ["fastest","safest"]   # sorted
dominated: bool, dominated_by: [int]       # values of the existing `rank`
lower_risk: bool                           # max_exposure == 0 and retreat_ok
```
**Top level (new):** `tradeoff: null | { text, safest_rank: int|null, fastest_rank: int|null, not_beaten_ranks: [int], ranking_note, time_note }`.
**Settings (new):**
```
time_model: { speeds_m_s: {upright, crawl, squeeze}, upright_head_m: 1.5, upright_width_m: 0.8, squeeze_margin_m: 0.15,
  entry_setup_s: 30, range_factor: 0.30, round_min: 0.5, risk_round: 0.01,
  includes: "...", excludes: "...", status: "assumption, not from a protocol or measurement" }
risk_weights: { exposure, clearance, retreat }, risk_weights_source: "request or default weights" | "default weights (the request put all weight on length)"
```
Default constants: `SPEED_UPRIGHT_M_S = 0.6`, `SPEED_CRAWL_M_S = 0.3`, `SPEED_SQUEEZE_M_S = 0.1`, `UPRIGHT_HEAD_M = 1.5`, `UPRIGHT_WIDTH_M = 0.8`, `SQUEEZE_MARGIN_M = 0.15`, `ENTRY_SETUP_S = 30`, `TIME_RANGE_FACTOR = 0.30`, `TIME_ROUND_MIN = 0.5`. Units: metres, seconds, minutes, m/s. Coordinates unchanged (scene frame, metres). Chart frame: pixels, origin top-left, y down; `px = x0 + t / xMax x (x1 - x0)`, `py = y1 - risk / yMax x (y1 - y0)`; `xMax = max(1.0, ceil(max_high / 0.5) x 0.5)`, `yMax = max(0.2, ceil(max_risk x 10) / 10)`; axes labelled with units. Errors: existing typed body `{code, message}` (422), 404 unknown structure, 503 busy.

## 9. Error-handling requirements
- A bad `speeds_m_s` (type, bound, unknown key, order, too many keys) gives a typed 422 and nothing is searched; messages never echo raw input beyond a fixed list of allowed keys.
- `no_route` and early returns keep their shape, now with `settings.time_model` and `tradeoff: null`. The UI shows the existing no-route text and "No routes to compare" in place of the chart and table.
- A response missing the new fields (older server, malformed): rows show "estimate not available", no chart, no crash. If the canvas cannot draw, the table and sentence still show with a visible note.
- Stale or failed stages follow the existing `runId` guard and "FAILED - partial" labelling; the chart is cleared with the routes.
- Zero-step routes, one route, all-equal routes, tied labels: defined above, tested, never an exception.

## 10. Security requirements
- `speeds_m_s` is untrusted: strict types, bounds, key whitelist, bounded size, validated server side. Client checks are convenience only.
- Every server string (reason, trade-off text, notes, `nearest_element`, labels, assumptions) is rendered with `textContent` or `esc`. Labels are mapped through a fixed whitelist (use a `Map` or `Object.hasOwn`, so keys such as `__proto__` have no effect). Colours come from constants, never from server data. No inline handlers, no `eval`, no new network destination.
- Response size and loop counts are bounded (k <= 10).
- Independent `security-auditor` review before COMPLETED; findings in `SECURITY_AUDIT.md`. No dataset, secret or unlicensed material committed; the golden and two-passage fixtures are generated from our own scenes.

## 11. Test cases
**Unit, server (`tests/test_route_tradeoff.py`)**
- Risk: the 0.53 example above (exact 0.5294 before rounding); length term 0 versus 1 gives the same risk; custom weights exposure 1, clearance 1, length 0, retreat 2 with terms 0.5, 0.25, any, 1 give 2.75 / 4 = 0.6875, reported 0.69; all weight on length falls back to defaults and sets `risk_weights_source`; all terms 0 gives 0.0 and all 1 gives 1.0; half-up rounding (0.125 reports 0.13).
- Regime boundaries (limits 0.6 x 0.5): (C, H) = (0.74, 1.8) squeeze; (0.75, 1.8) crawl; (0.8, 1.5) upright; (0.8, 1.49) crawl; (2.0, 0.64) squeeze; (2.0, 0.65) crawl; (2.0, 1.5) upright; (0.6, 0.5) squeeze; with width limit 1.0 the squeeze line moves to 1.15.
- Time, hand-computed (limits 0.6 x 0.5): (a) steps L = 1.0 upright (C 2.0, H 1.8), 2.0 crawl (C 2.0, H 1.0), 0.5 squeeze (C 0.7, H 1.5): travel 1/0.6 + 2/0.3 + 0.5/0.1 = 13.33 s, nominal 43.33 s = 0.72 min, reported [0.5, 0.5, 1.0] (low 40.26 s, high 49.05 s). (b) L = 6.0 upright, 9.0 crawl, 1.0 squeeze: travel 50 s, nominal 80 s = 1.33 min, reported [1.0, 1.5, 1.5]. (c) 9.0 m upright: 45 s = exactly 0.75 min rounds half up to 1.0, range [0.5, 1.0, 1.0]. (d) zero steps: allowance only, [0.5, 0.5, 0.5]. (e) always low <= nominal <= high and all values multiples of 0.5. Recompute these three with the actual constants if the implementer changes any; the tests pin the named constants, not real-world truth.
- Monotonicity: seeded random step lists: appending a step, scaling lengths up, or moving a step to a slower regime never lowers travel time.
- Scene level (corridor helpers, k = 1, zone radius 0.1): `_tunnel(width=2.0, height=1.8)` is all upright and `travel_s` equals `length_m / 0.6` within 0.1 s; `height=1.0` all crawl (`/ 0.3`); `width=0.7, height=1.5` with `width=0.6, retreat_width=0.6` all squeeze (`/ 0.1`). A tunnel with a low-roof half and a tall half switches regime mid-route and `regime_m` sums to `length_m` within 0.05. Compare with a 0.1 s tolerance, not at a rounding edge. Halving all speeds via the request roughly doubles `travel_s`.
- Pareto and labels on hand-built route lists (risk, minutes), each checked for exact `labels`, `safety_rank`, `time_rank`, `dominated`, `dominated_by`: one route (no labels, not dominated); three equal routes (no labels, ranks all 1, none dominated); A (0.2, 1.0) and B (0.4, 2.0) (B dominated by A, A has both labels); front A (0.2, 3.0), B (0.4, 2.0), C (0.6, 1.0) (none dominated, safest A, fastest C, time ranks 3, 2, 1); A (0.2, 1.0), B (0.2, 2.0) (B dominated on equal risk); A (0.2, 1.0), C (0.5, 1.0) (C dominated on equal time); mixed A (0.2, 3.0), B (0.4, 2.0), C (0.5, 2.5), D (0.3, 3.0) (C dominated by B, D dominated by A, A and B not beaten); tie-break A (0.2, 2.0), B (0.2, 1.0) (B safest and fastest); risk 0.304 versus 0.301 tie at 0.30. Shuffling input order gives the same result by `rank`.
- Trade-off text per case in FR-8, including exposure and retreat clauses, numbers equal to the route fields, no word `safe` or `safer` in server prose except the one allowed quoted sentence in `ranking_note`, and no "lower risk" phrase in a caveat for a route with `lower_risk == false` except the exact negation.
- Regression: golden equality on every pre-existing key; `rank`, `score`, order and `verdict` unchanged; `git diff` shows no edited existing test; response determinism (two calls equal, minus `elapsed_s`).
- Hostile `speeds_m_s`: zero, negative, 0.01, 2.5, NaN, Infinity, 1e308, True, strings, None, nested objects, unknown key, a 10,000-character key, more than 3 keys, squeeze greater than crawl, crawl greater than upright: each a 422 with `{code, message}` (or pydantic detail), never 500, no raw echo.

**Integration.** Real endpoint on `staged_cavity` (k = 3 and 5): every route has all new fields; an independent brute-force pairwise dominance check written in the test agrees with `dominated_by`; `no_route` responses carry `settings.time_model` and `tradeoff: null`; two-passage scene: safest and fastest are different routes and the trade-off text quotes their exact numbers. Save that response as `tests/fixtures/routes_two_passages.json`.

**Unit, frontend (`tradeoff.test.ts`).** Formatters (risk, minutes, range, regime evidence); badge model from server fields only, including contradictory fields shown as given (proves no recomputation); unknown or `__proto__` labels ignored; `chartModel` exact pixel positions for hand-set routes (axis rules above), front line ordered by time, coincident points get distinct label offsets, missing fields give "estimate not available"; escaping of hostile strings; existing `routeRows` tests unchanged and green.

**End-to-end (Playwright, offline, `tradeoff.spec.ts`).** (1) Real backend, `staged_cavity`: after REFINED, each `cmd-route-row` shows risk and time with the assumption wording, `data-points` equals the number of rows and table rows, the assumptions panel and trade-off text are present, no `\b(is|are|be|deemed|certified|confirmed)\s+safe\b` anywhere in the Commander text, zero non-same-origin requests, no console errors. (2) Test named as mocked: the saved two-passage response fulfils `/routes`; SAFEST and FASTEST badges are on different rows, one row says `BEATEN by Route N` where the fixture says so, the sentence quotes fixture numbers, the safest row with exposure shows the caveat and not "lower risk", the plan entry label shows the words. State in `TEST_REPORT.md` that this tests the UI contract, not the model. (3) Hostile strings in reason, text, labels and `nearest_element` render as literal text, no dialog or injected element. (4) Malformed response does not crash. (5) The canvas has `role="img"`, an `aria-label`, and the table is the keyboard- and screen-reader-reachable equivalent.

**Negative and performance.** Measure and record: added server time, response size at k = 10, redraw time for 10 routes (targets in section 4).

**Engineering validation with known ground truth (`scripts/eval_route_tradeoff.py`).**
- Scenes: the six generator cases x seeds 0 to 4 (for the five cases with no designed victim, victim at the footprint centre of all vertices at ground + 0.45 m, voxel 0.1 then 0.2 if too large; count `no_route` and grid-too-large honestly), plus the constructed two-passage variants and 20 seeded random corridors, labelled constructed.
- Invariants checked on every scene with routes, by code written independently of the server annotation: I1 low <= nominal <= high and multiples of 0.5; I2 among routes entirely in one regime, longer is never faster; I3 at least one route is not beaten; I4 `safest` has the minimum risk and `fastest` the minimum nominal time; I5 every `dominated_by` entry truly dominates and no route outside any list is dominated; I6 `rank` equals the (score, length) sort; I7 uniform speed x 1.3 divides `travel_s` by 1.3 within 0.1 s. Any failure is recorded as a bug, not tuned away.
- Reported, not tuned: how often safest differs from fastest; how often all routes tie on time (resolution effect); regime share of route length; ranking change with speeds +/-30% (uniform and each regime alone): share of scenes where the fastest identity or the not-beaten set changes.
- The report lists what is not validated: real rescuer speeds, real collapse behaviour, whether a route is passable in practice, the accuracy of any time, risk as a probability, load of the rescuer on the structure, whether the search finds the time-optimal route (it does not optimise time), and anything on real sites. The generator and solver share assumptions.

## 12. Acceptance criteria
1. Golden regression: every pre-existing key equals the golden file; existing route tests pass without edits.
2. Risk examples give 0.53 and 0.69 exactly; changing the length term never changes risk.
3. All regime-boundary cases and time worked examples (a) to (d) pass exactly; scene-level times within 0.1 s of the hand formula.
4. Every hand-built Pareto set returns exactly the stated labels, ranks, `dominated` and `dominated_by`, independent of input order; at most one `safest` and one `fastest`; none when everything ties.
5. Two-passage scene: safest and fastest differ, at least two routes are not beaten, and the trade-off text quotes the routes' own numbers.
6. Every hostile `speeds_m_s` case is a typed 4xx (none 500, no raw echo); `no_route` responses still carry `settings.time_model`.
7. Playwright: both numbers and the assumptions panel visible; badges are text; chart points = rows = table rows; hostile text is inert; zero external requests; wording regexes pass on the whole Commander text.
8. Vitest pure-helper tests pass, including the "no recomputation" and whitelist cases.
9. Validation report generated from the JSON; invariants I1 to I7 hold on 100% of scenes with routes (failures logged as bugs); every figure in the report equals the JSON (a test); the not-validated list is present; tie rates and sensitivity are shown as measured.
10. Performance numbers measured and recorded (targets stay targets if not met).
11. All earlier tests pass; ruff and `tsc` clean; Vitest and Playwright also run under the outbound-deny sandbox profile (say if pytest was not); `security-auditor` and QA passes done with no open Critical or High finding; docs updated.

## 13. Documentation requirements
- `CODEBASE_GUIDE.md`, from the real source: risk versus score, the regime rule and its constants, rounding and why ties are compared on reported values, `annotate_tradeoff`, the chart geometry, and likely judge questions ("Is the safest route safe?", "Where do the speeds come from?", "Why do all times look equal?", "Is the fastest route the fastest possible?").
- `TEST_REPORT.md`: new tests, results, the mocked-versus-real note, measured performance, step-1 measurement, what was not verified. `Project_Status.md`: ITERATION_015 entry with branch, state, honest limits. `DECISIONS.md`: D-029. `STABILITY_ENGINE.md`: "Route time and trade-off". `DEMO_SCRIPT.md`: step 7 gains "open the Commander tab, read risk and time together, read the trade-off sentence; say that speeds are assumptions". `EVAL_REPORT.md` and the shared limitations list are not changed (say so).
- Move this prompt through `drafts/`, `approved/`, `completed/` per `CLAUDE.md` with dated append-only amendments.

## 14. Explicit out-of-scope items
- Digging or removing blocks to open routes; shoring or propping routes or their time; extraction and retreat time; multi-victim; live updates; Part A.
- Changing the search, the combined score, its weights, `rank` or the verdict; a time-aware or Pareto-aware search.
- Changing the shared limitations list or `EVAL_REPORT.md`; a seventh generator case (see Blocking question 3).
- Showing the new fields in the Structure tab list; any UI to edit the speeds.
- Calling anything "safe", certifying, real rescuer speed data, field validation, hardware.

---

## Assumptions
- A1: Two separate axes. Risk is the existing exposure, clearance and retreat terms with the existing normalised weights, renormalised without length; the combined score, `rank` and `verdict` stay as they are.
- A2: Time constants (0.6, 0.3, 0.1 m/s; 1.5 m and 0.8 m upright thresholds; 0.15 m squeeze margin; 30 s allowance; +/-30% range) are placeholders, all labelled as assumptions. None comes from a protocol or a measurement. The implementer may change a value only with the same labelling and a recorded reason.
- A3: Labels, ranks and dominance compare reported values (risk to 2 decimals, time to 0.5 min). Differences below that are ties. This avoids showing a route as "fastest" while another displays the same time.
- A4: Ranks use competition ranking. A label is given only when routes actually differ on that axis; a single route gets no comparative labels.
- A5: The shared limitations list stays unchanged (its ids and the count of 9 are pinned by tests and the generated report); the time assumptions appear in the response and on the Commander screen instead.
- A6: The Commander requests k = 3, so all returned routes are displayed; `routeRows` is called with the full count.
- A7: The 0.5 min rounding plus a 30 s allowance may make short-route times tie on the staged cavity. This is a prediction from the scene geometry, to be measured in step 1, not a result.
- A8: For the five generator cases without a designed victim, the script uses a stated victim rule and reports many `no_route` outcomes honestly; the multi-route evidence comes mainly from the constructed scenes, which are not generator output and not claims about real rubble.
- A9: Voxel resolution (0.1 m) means widths are multiples of 0.1 m, so the 0.75 m squeeze line never falls on a measured width at that voxel size; boundary tests use the pure functions.
- A10: `speeds_m_s` is exposed in the API for sensitivity work only; the UI does not send it.
- A11: The server composes the trade-off sentence so it is tested in Python; the client displays it.
- A12: Whether `frontend/e2e` tests start the backend as `structure.spec.ts` does was read, but the exact config was not checked in drafting; follow the existing pattern.

## Blocking questions (defaults apply if unanswered)
1. Label wording: show the badge "SAFEST (lowest estimated risk)" as requested, or use "LOWEST RISK" only? ITERATION_009 Q3 set "lower risk, never safe". Default: show "SAFEST" with the plain sentence that it does not mean safe, with the word kept out of all server prose.
2. Time resolution: keep 0.5 min rounding and a 30 s set-up allowance, or show 0.1 min? Coarse rounding may make short routes tie. Default: 0.5 min and 30 s, both named constants; the tie rate is reported.
3. Add a seventh generator case (a short tight passage against a longer wide one) so the live Commander demo can show a real trade-off? It changes the six-case list that tests iterate over. Default: no. The trade-off is shown through constructed scenes in tests and the saved-response e2e test, and the live demo shows whatever `staged_cavity` gives.

## Change log
- 2026-12-19: DRAFT created by `/feature` (prompt-engineer agent); status set to REVIEW. Not approved; nothing implemented. Implementation starts only after the developer types `APPROVE ITERATION_015`.
- 2026-12-19: Approved by the developer (`APPROVE ITERATION_015`); status IMPLEMENTING. Open questions take their defaults (SAFEST badge with the plain note; 0.5 min and 30 s; no seventh generator case).
- 2026-12-19 amendment (implementation): the draft's tie-break test "A (0.2, 2.0), B (0.2, 1.0): B safest and fastest" contradicts FR-3 ("if every route ties on risk there is no `safest` label"). FR-3 is followed: B gets `fastest` only. The trade-off text for a route labelled safest that still has exposure says "but it passes within 0.4 m of a possible keystone" (the draft showed the caveat only in the row). The search can return several variants of one passage before a second passage is tried; the constructed two-passage test therefore flags the tight passage's walls as likely keystones so the second passage is found.
