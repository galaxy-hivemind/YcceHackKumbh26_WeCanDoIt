# Decision Log

Append-only. Reverse a decision by adding a new entry that supersedes it.

## D-001 — Technology stack (2026-12-18) — Proposed
Python 3.13 backend (NumPy/SciPy, FastAPI) + TypeScript/Three.js frontend. Rationale and rejected alternatives: `docs/architecture/TECH_STACK_DECISIONS.md`. Pending confirmation by both developers.

## D-002 — Physics engine (2026-12-18) — Open
Custom NumPy/SciPy solver vs. PyBullet-class library. Decide after a spike in the structural slice; do not pick before.

## D-003 — Claude Code as the only AI tool (2026-12-18) — Accepted
No additional paid AI service or independent agent. Specialised subagents live in `.claude/agents`.

## D-004 — Prompt approval protocol (2026-12-18) — Accepted
Implementation requires the exact message `APPROVE ITERATION_NNN`; enforced by instruction plus a hook that echoes the exact approval (`.claude/hooks/hooks.py`). The hook cannot stop Claude from ignoring the instruction; it makes non-approval explicit.

## D-005 — Security auditor is read-only by tool restriction (2026-12-18) — Accepted
Agent has only Read/Grep/Glob. Scanners are run by the main session via `/audit-project`.

## D-006 — Package name `subsurface`, not top-level `signal` (2026-12-18) — Accepted
ITERATION_001 proposed `src/signal`; a top-level package named `signal` would shadow Python's standard-library `signal` module. Code lives in `src/subsurface/{signal,localization,api}` instead (absolute import `subsurface.signal` is unaffected).

## D-007 — SNR definition for synthetic data (2026-12-18) — Proposed
In-band (40–800 Hz) signal power ÷ in-band noise power, whole record, per channel, in dB; noise independent per channel. The handbook does not define SNR (PRD Q3); revisit when organisers answer.

## D-008 — Synthetic source signal and velocity prior (2026-12-18) — Proposed (assumptions)
Source = band-limited (60–600 Hz) random tapping/scratching emission; analysis velocity prior N(3000, 300) m/s with truth equal to the prior mean in the main sweep. Both are placeholders until real signal and medium parameters are known (PRD Q2, Q5); neither is a verified material property.

## D-009 — Credible-region scale calibrated on synthetic seeds (2026-12-18) — Accepted with caveat
`TdoaConfig.cov_inflation = 0.17` (pooled 90th percentile on seeds 0–99). Held-out coverage 66–100 % by condition; the UI labels the region "approximate". Re-calibrate when real data exist.

## D-010 — E2E tooling and frontend stack (2026-12-18) — Accepted
Vite + TypeScript + Three.js, Vitest for unit tests, Playwright (Chromium headless shell, one-time download at dev time) for end-to-end. Production bundle is static and served by the Python backend; no CDN.
