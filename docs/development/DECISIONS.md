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
