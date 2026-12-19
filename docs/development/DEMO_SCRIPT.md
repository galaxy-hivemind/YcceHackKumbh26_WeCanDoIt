# Demo script (about three minutes, fully offline)

Run `uv run python -m subsurface.api.app`, open http://127.0.0.1:8765 with the network switched off. The Playwright
test `demo script runs end to end` in `frontend/e2e/demo.spec.ts` performs exactly these steps. Say in every step
what is simulated. This is decision support for rescuer judgement; never call a result "safe" or a candidate "confirmed".

| # | Time | Do | Say | Simulated or not |
|---|---|---|---|---|
| 1 | 0:00 | Header: point at "Local only - no network resources". | "Nothing leaves this laptop." | Real: no network calls (checked by tests). |
| 2 | 0:10 | Map + depth tab, scenario "Buried knock (synthetic taps)", press Generate & analyse. | "Eight sensors, a knock buried 2-8 m down. The banner gives a candidate position and depth for a rescuer to verify." | Sensors and rubble are simulated; the localizer is real code. |
| 3 | 0:40 | Scenario "Empty rubble + generator (decoy)", analyse. | "A running generator must not be reported as a survivor." Verdict: NO_CANDIDATE. | Simulated decoy (our own generator comb). |
| 4 | 1:00 | Structure tab, case "staged cavity", Create scene, show the feature sheet. | "The rubble is described by a sheet. Values marked AI are suggestions with a confidence." | Scene simulated. The sheet is filled by hand (no CNN yet). |
| 5 | 1:20 | Analyse. Point at red / amber / green outlines and the table. | "Red is a keystone: removing it drops more than 5 cm. Every colour has a word and a share of runs." | Static rigid-block model, unreviewed damage factors. |
| 6 | 1:50 | Pick an element, "Show what happens". | "Before anyone touches it, we see what moves." | Same model. |
| 7 | 2:00 | Find routes to the victim. | "Lower risk than the others, not safe. Clearances are assumed." | Route search on the simulated cavity; victim position is given by the scene. |
| 8 | 2:20 | Suggest props, show FoS (roof slab). | "Factor of Safety for the beam only: 200 kg rescuer, aftershock. Walls are not checked." | Beam model; strengths are unreviewed assumptions. |
| 9 | 2:40 | Commander tab, Run commander view. | "One screen: a preliminary answer within seconds, refined after, with the evidence next to each result." Point at the limitations list. | All simulated; stage badge shows PRELIMINARY then REFINED. |

## If something goes wrong
- A red error banner is a real message (for example a refused scene); read it out, do not hide it.
- Step 9 add-on (ITERATION_015): under "Routes to the victim" read the risk and the time of each route, then the sentence under "Risk and time together". Say plainly that the speeds are assumptions and that "safest" means lowest estimated risk, not safe. On the staged cavity every route is short and wide, so all routes may tie on both numbers (an honest result, shown as "tie"); the trade-off itself is demonstrated by the constructed two-passage scene in `tests/fixtures/routes_two_passages.json` and in `docs/quality/ROUTE_TRADEOFF_REPORT.md`.
- If a step is slow, say so; the Commander view shows PRELIMINARY until the refined run is done.

## What not to claim
Real-site performance, certified safety, a confirmed survivor, a perception model (ITERATION_010 is not built), or
that the Factor of Safety covers walls or connections. The limitations list in the Commander tab is the honest summary.

## Photo overlay (ITERATION_014)
1. Structure tab, make a scene, choose a bridge or wall photo (not a dataset photo from the repository: none is stored), press "Read photo".
2. Show the shaded tiles and the legend: each class has its own colour, pattern and outline; the legend gives the whole-photo precision with its interval.
3. Hover a tile: the text says "tile probability" for that one tile. Click a suggestion row: the other classes dim. Escape clears.
4. Read the line under the picture: "Unshaded does not mean undamaged"; point at the measured overlay reliability.
5. Upload a dark or blurred photo: the photo is shown with no highlights and the reason.
