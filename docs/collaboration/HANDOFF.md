# Handoff Log

Newest entry first. Written by `/handoff`. No credentials or personal data.

---
## 2026-12-18 (iteration 1) — Developer: unconfirmed — Branch `feat/victim-localization`

- **Completed:** ITERATION_001 implemented after `APPROVE ITERATION_001`: `src/subsurface/` (signal, localization, api), `frontend/` (Vite + TS + Three.js), eval script, tests, docs (CODEBASE_GUIDE, ENGINEERING_VALIDATION, TEST_REPORT, DECISIONS D-006..D-010, SECURITY_AUDIT SEC-001..011).
- **Status:** VERIFYING, not COMPLETED (see Project_Status "Why not COMPLETED"). Prompt file is still in `docs/prompts/approved/`.
- **Tests performed:** pytest 69 pass, Vitest 4, Playwright 4, ruff clean, workflow validator 0 failures. Held-out sweep on synthetic data: median error 0.04-0.53 m over −5..−10 dB, 0/300 noise-only false detections, region coverage 66-100 % vs nominal 90 %.
- **Pending:** independent retest of security fixes; `qa-engineer` run; regression-guard test; decide on DETECTED wording; push (not done, needs developer approval). PR #1 still lacks the PRD commit.
- **Risks:** all numbers are from our own forward model; the 0.17 covariance factor is tuned on it; real data may differ.
- **Setup note:** `uv sync`, `npm --prefix frontend install`, `npx playwright install chromium` need network once.

---
## 2026-12-18 (later) — Developer: unconfirmed — Branch `chore/dev-environment-init`

- **Completed:** branch pushed; `main` created as an empty root commit; **PR #1 opened (not merged)**; `PRD.md` v0.2 written from handbook pp. 38–40 (77 requirements, traceability matrix, 17 open questions); status docs updated.
- **State:** the commit containing `PRD.md` and these doc updates is local only, **not pushed**; PR #1 does not include it yet.
- **Tests performed:** `python3 scripts/validate_workflow.py` earlier (0 failures). PRD checked for unique requirement IDs and matrix coverage by script. No product tests exist.
- **Pending:** push the PRD commit; review PR #1; answer PRD §24 questions; run the three spikes (PyBullet/OpenSeesPy offline, Yjs LAN sync, offline bundle); revise D-002.
- **Risks:** docs `ROADMAP.md`, `FEATURE_BACKLOG.md`, `THREAT_MODEL.md`, `DECISIONS.md` conflict with the PRD (offline last; P2P unscoped; custom solver). Not yet edited.
- **Next action:** `/feature` for the first slice after the spikes.

---
## 2026-12-18 — Developer: unconfirmed — Branch `chore/dev-environment-init`

- **Completed:** repo audit; stack proposal; architecture; `CLAUDE.md`; 5 agents; 7 skills; 4 hooks; quality, tracking and collaboration docs; workflow validator.
- **State:** committed locally as `56fdafb` (`chore(workflow): initialize Claude Code dev environment and project docs`, 40 files), later amended to include this doc correction, so the final hash differs (`git log -1`). **Not pushed, no PR opened, not merged.** Remote `main` is empty.
- **Tests performed:** `python3 scripts/validate_workflow.py` (0 failures on re-run; details in `TEST_REPORT.md`); `./scripts/check.sh` skipped Python/frontend tests and gitleaks (not available). No product tests exist.
- **Pending:** team review of D-001 (stack) and repo visibility; install scanners; push and PR (needs developer approval).
- **Risks:** skills/agents/hooks were verified structurally and hook logic by script, but not end-to-end inside a fresh Claude Code session (see final report).
- **Next action:** review, then `/feature` for the localization slice (ROADMAP S1).


## Handoff — ITERATION_002 (2026-12-18)
- Branch `feat/knock-detector` (from `feat/victim-localization`), nothing committed or pushed. Uncommitted `pyproject.toml`/`uv.lock` (physics group) are unrelated and were left alone.
- To run the demo on a new machine: `uv run python scripts/build_clip_bank.py` (needs `data/raw/esc50/x`), `uv run python scripts/train_detector.py` (about 4 min), `npm --prefix frontend run build`, `uv run python -m subsurface.api.app`, open http://127.0.0.1:8765.
- Do next: confirm operating-point default (D-012), run `security-auditor` and `qa-engineer` on `src/subsurface/detection/`, `api/app.py` changes, then COMPLETED; do not tune on blind data.
