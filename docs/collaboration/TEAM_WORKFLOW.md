# Team Workflow (Developer A and Developer B)

Real names are not recorded; use Developer A / Developer B until confirmed. GitHub is the single source of truth; private Claude conversations and local memory are not.

## Starting a session (Claude does this; you can ask "run the session-start protocol")
1. `git branch --show-current`, `git status`; `git fetch` and compare with `origin` (read-only). Never auto-pull over uncommitted work; if local and remote conflict, stop and report.
2. Read `CLAUDE.md`, `Project_Status.md`, `HANDOFF.md` (latest entry), `ARCHITECTURE.md`, `CODEBASE_GUIDE.md`, relevant `DECISIONS.md` entries and approved prompts; list open Critical/High findings and bugs.

## Doing work
- Take a backlog item (`FEATURE_BACKLOG.md`), put your identifier as owner in a small PR or commit, and branch `feat/<slug>` from up-to-date `main`.
- Use `/feature` → review the draft file → `APPROVE ITERATION_NNN`. Iteration numbers: before drafting, `git fetch` and check `docs/prompts/*` on `origin/main` and open PRs for the highest number; if both developers might draft at once, Developer A uses odd and Developer B even numbers until merged.
- One owner per file area (see `OWNERSHIP.md`). Touching the other's area: say so in the PR and coordinate first.

## Ending a session
Run `/handoff`, commit on your branch, open or update a PR. Neither of you pushes or merges without explicit approval; no force-push.

## Picking up the other's work
`git fetch`, check out their branch or pull merged `main`, read the newest `HANDOFF.md` entry and the iteration file's status, then continue from "next recommended action". If the iteration file and the code disagree, trust the code and the tests, and fix the docs.

## Resolving documentation conflicts
Docs that both edit (`Project_Status.md`, `HANDOFF.md`, `FEATURE_BACKLOG.md`) are append/table-row oriented to keep conflicts small. On conflict, keep both sides' facts, re-verify against git history, then commit the merge as a reviewed change.
