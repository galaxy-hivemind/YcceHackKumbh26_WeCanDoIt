# SUB-SURFACE

Zero-connectivity under-debris life localization and structural bearing-capacity OS — HackKumbh 2026, YCCE Nagpur. Offline-first rescue **decision-support** prototype (not a certified safety assessment).

**Status:** ITERATION_001 (victim localization on synthetic data) implemented on branch `feat/victim-localization`; not merged. See `docs/development/Project_Status.md`.

## For developers
- Read `CLAUDE.md` (rules for every Claude Code session) and `docs/collaboration/TEAM_WORKFLOW.md`.
- Propose a feature: `/feature <idea>` → edit the draft in `docs/prompts/drafts/` → `APPROVE ITERATION_NNN`.
- Check the setup: `./scripts/check.sh`.
- Architecture: `docs/architecture/ARCHITECTURE.md`; stack: `docs/architecture/TECH_STACK_DECISIONS.md`.

## Run it (offline after the one-time install)

```bash
uv sync                                   # Python deps (needs network once)
npm --prefix frontend install             # frontend deps (needs network once)
npm --prefix frontend run build           # builds frontend/dist
uv run python -m subsurface.api.app       # serves http://127.0.0.1:8765 (loopback only)
```

Tests: `uv run pytest`, `npm --prefix frontend test`, `npm --prefix frontend run e2e` (needs `npx playwright install chromium` once), or `./scripts/check.sh`.
Evaluation sweep: `uv run python scripts/eval_localization.py --cases 100 --out /tmp/eval.json`.


## ITERATION_002 — knock detector and clutter rejection (synthetic geometry + ESC-50 audio)
One-time (offline, needs ESC-50 unpacked in `data/raw/esc50/x`, git-ignored, CC BY-NC):
```bash
uv run python scripts/build_clip_bank.py
uv run python scripts/train_detector.py
npm --prefix frontend run build
uv run python -m subsurface.api.app   # open http://127.0.0.1:8765
```
Pick a scenario and an operating point in the left panel. Held-out evaluation: `uv run python scripts/eval_detection.py --out docs/quality/eval_iter002_test.json` (refuses to overwrite). Results and limits: `docs/quality/ENGINEERING_VALIDATION.md`.
