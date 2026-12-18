# Ownership

Identities are neutral until confirmed. Ownership prevents two people editing the same files at once; it is not exclusivity of knowledge — both must be able to explain every module to judges.

| Area | Owner | Notes |
|---|---|---|
| Signal processing, localization, decoy rejection (`src/signal`, `src/localization`) | Developer A (proposed) | S1, S2 |
| Geometry, structural, defects, planning (`src/geometry`, `src/structural`, `src/defects`, `src/planning`) | Developer B (proposed) | S3–S8 |
| API contracts (`src/api`) | Shared — coordinate in PRs | Any schema change needs both reviews |
| Frontend (`frontend/`) | Split by view: localization view → A, structural view → B | Shared 3D scene code needs coordination |
| Docs under `docs/` | Author updates their own; shared files are append/row-based | See TEAM_WORKFLOW |
| `.claude/`, `CLAUDE.md` | Shared — change via PR with both approving | |

Reassignments are made by editing this file in a PR.
