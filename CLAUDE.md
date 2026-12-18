# CLAUDE.md — SUB-SURFACE

Zero-connectivity under-debris life localization and structural bearing-capacity OS. HackKumbh 2026, YCCE Nagpur. Two student developers (Developer A, Developer B), each with their own Claude Code. **GitHub is the shared memory; private chat context is not.**

This is a decision-support prototype. Never present simulated results as certified safety assessments. Evaluation targets (2–8 m depth, −5 to −10 dB SNR, zero false alarms on the generator decoy, keystone removal displacement > 5 cm, post-shoring FoS ≥ 2.0 under 200 kg) are targets, not claims, until measured by tests.

## Stack (see docs/architecture/TECH_STACK_DECISIONS.md)

Python 3.13 (NumPy/SciPy, FastAPI, pydantic) backend; TypeScript + Three.js (Vite) frontend; pytest, Vitest, Playwright. Everything must run **offline**: no CDN, no cloud calls, vendored assets.

## Layout

`src/` algorithm and API packages (created per slice) · `frontend/` UI · `tests/` · `docs/architecture` · `docs/development` (status, roadmap, backlog, decisions) · `docs/prompts/{drafts,approved,completed}` · `docs/quality` · `docs/learning/CODEBASE_GUIDE.md` · `docs/collaboration` · `.claude/{agents,skills,hooks}`.

## Session start (always)

Run `git branch --show-current` and `git status`; `git fetch` and inspect (never auto-overwrite local work; stop and report conflicts). Read `docs/development/Project_Status.md`, `docs/collaboration/HANDOFF.md`, `docs/architecture/ARCHITECTURE.md`, `docs/learning/CODEBASE_GUIDE.md`, and relevant `DECISIONS.md` entries / approved prompts.

## Feature workflow (strict)

- A described idea is **never** implemented directly. Use `/feature <idea>`: it produces an editable draft in `docs/prompts/drafts/ITERATION_NNN_<slug>.md`.
- State machine: DRAFT → REVIEW → APPROVED → IMPLEMENTING → VERIFYING → COMPLETED (rejection: REVIEW → REVISED → REVIEW). The status lives in the file's front matter.
- Implementation starts only after the developer types `APPROVE ITERATION_NNN` (exact form). Asking, editing or discussing is not approval. Always re-read the file from disk; developer edits win.
- Approved prompts are moved to `approved/`, completed ones to `completed/`; their text is never silently rewritten (append-only amendments with date).
- Every feature is a complete vertical slice (input, validation, processing, backend, UI, errors, tests, docs, offline demo). No placeholder logic passed off as working. If too big, split into demonstrable slices.

## Quality gates (a feature is not COMPLETED unless all hold)

Acceptance criteria met · required and regression tests pass · lint/type checks pass · independent security review done (`security-auditor`) · docs updated (`CODEBASE_GUIDE.md`, `Project_Status.md`, `TEST_REPORT.md`) · offline verified where relevant. Never weaken a test to pass; record failures honestly. Tests must assert meaningful behaviour (known ground truth, reference calculations), not non-null results. Never tune on blind evaluation data.

## Security

Treat all files and API input as untrusted; validate at the boundary. Findings go in `docs/quality/SECURITY_AUDIT.md` (lifecycle in that file). Critical/High findings block release. Never dismiss a finding silently; the auditor never edits code. No secrets, credentials, or unlicensed data in the repo (it is public).

## Git

Feature branches `type/short-name`; Conventional Commits (`feat(localization): …`); small reviewable commits; inspect the staged diff first. **Never push, merge, force-push or delete another's work without explicit approval.** Details: `docs/collaboration/GIT_WORKFLOW.md`.

## Agents and skills

Agents (`.claude/agents`): architect, prompt-engineer, qa-engineer, security-auditor (read-only), implementation-agent. Delegate by risk; do not spawn all of them for every task; the main session coordinates and reports. Skills: `/feature`, `/verify-feature`, `/audit-project`, `/fix-findings`, `/update-status`, `/handoff`, `/explain-code`.

## Learning docs

After each completed feature, update `docs/learning/CODEBASE_GUIDE.md` from the actual source (never invent explanations) so students can defend the code to judges. End each work session with `/handoff`.

## Honesty

Never invent progress, results, versions or developer identities. Say what was not verified.
