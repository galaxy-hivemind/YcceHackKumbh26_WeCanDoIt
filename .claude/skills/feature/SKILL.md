---
name: feature
description: Primary entry point for any feature idea. Turns a natural-language request into an editable implementation prompt draft, manages review/approval, and only after `APPROVE ITERATION_NNN` runs implementation, verification and documentation.
argument-hint: <feature description>  |  APPROVE ITERATION_NNN
disable-model-invocation: true
---

# /feature

Usage: `/feature Implement the victim localization engine using multi-channel seismic signals and TDOA.`

**Never implement from the idea itself.** Statuses (in the draft's front matter `status:`): DRAFT → REVIEW → APPROVED → IMPLEMENTING → VERIFYING → COMPLETED. Rejection or edits: REVIEW → REVISED → REVIEW.

## Stages 1–3: Understand, clarify, analyse
1. Run the session-start checks from `CLAUDE.md`. Read `docs/development/Project_Status.md`, `docs/architecture/ARCHITECTURE.md`, `docs/learning/CODEBASE_GUIDE.md`, `DECISIONS.md`, `FEATURE_BACKLOG.md` and related source/tests.
2. Ask only essential questions (max 3). Otherwise assume and record the assumption.
3. If the work is cross-module or risky, call the `architect` agent for impact analysis.

## Stage 4–5: Draft
4. Call the `prompt-engineer` agent with the request plus gathered context.
5. Pick the next free ID: scan `docs/prompts/{drafts,approved,completed}` for `ITERATION_NNN_*` and use max+1 (zero-padded to 3).
6. Save `docs/prompts/drafts/ITERATION_NNN_<slug>.md` using this front matter, then the agent's 14 sections, assumptions, and a "Change log" section:

```
---
iteration: NNN
title: <title>
status: DRAFT
created: <YYYY-MM-DD>
author: <Developer A | Developer B | unconfirmed>
---
```
7. Display the full prompt in chat, tell the developer the file path, and set `status: REVIEW`.

## Stage 6: Review
The developer may edit the file, ask for changes, regenerate, or reject. Before acting on the draft **always re-read the file from disk**; if it differs from your last version, say so and use the developer's version. Never overwrite their edits; apply requested changes surgically and log them in "Change log". Rejected → `status: REVISED`, revise, back to REVIEW.

## Stage 7: Approval
Only the exact message `APPROVE ITERATION_NNN` (NNN matches) from the developer is approval (a hook echoes it into context as `[approval-gate]`). Discussing, praising or editing the prompt is not approval. If the file changed after your last display, show the diff summary and ask for re-approval.

## Stage 8: Execute
1. `git mv` the file to `docs/prompts/approved/`, set `status: APPROVED` then `IMPLEMENTING`, record the approval date. From now on the text above the change log is frozen; add only dated amendments.
2. Confirm a feature branch exists (`feat/<slug>`); create it if on `main`. No commits to `main`.
3. Delegate to `implementation-agent` (or implement in-session if small), passing the file path.
4. Set `VERIFYING`; run `/verify-feature NNN` (QA agent + security-auditor for anything touching input parsing, API, files, or life-safety logic).
5. Update docs: `CODEBASE_GUIDE.md` (use `/explain-code` conventions), `TEST_REPORT.md`, `Project_Status.md`, `HANDOFF.md`, `DECISIONS.md` if applicable.
6. Only if every quality gate in `CLAUDE.md` holds: set `COMPLETED`, move the file to `docs/prompts/completed/`, write an implementation report. Otherwise leave it in `VERIFYING` and report failures honestly.

## Stage 9: Preserve
Approved/completed files are history. Do not rewrite them. Do not commit, push or merge without explicit developer approval.
