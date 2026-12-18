# Test Strategy

Applies from the first product slice. Commands marked **(planned)** do not work until the slice that creates the toolchain lands; only `./scripts/check.sh` and `python3 scripts/validate_workflow.py` work today.

## Levels

| Level | Tooling | What it proves |
|---|---|---|
| Unit | pytest, hypothesis | Functions/classes against analytic or reference answers (e.g. a known delay recovers the exact lag; a cantilever matches the closed-form deflection) |
| Integration | pytest + FastAPI TestClient | Module hand-offs and API data contracts (schemas validated both ways) |
| End-to-end | Playwright | Input file → API → 3D UI shows the result, in a browser with network disabled |
| Regression | full suite on every branch before PR | Earlier slices still pass; fixed bugs keep a failing-before test |
| Negative | pytest | Malformed/truncated/oversized files, NaN/Inf samples, wrong channel counts, zero-length input, bad geometry, missing files: clear errors, no crash, no partial output |
| Performance | pytest-benchmark / timing asserts | Processing time and peak memory recorded in TEST_REPORT with machine spec; budgets set per slice |
| Offline | test with network blocked | App starts and completes the demo flow with no network and no CDN requests |
| Engineering validation | see ENGINEERING_VALIDATION.md | Physics/structural results vs independent references |

## Rules

- No assertion-free or non-null-only tests. Assert numbers with tolerances and state why the tolerance is justified.
- Never loosen a tolerance or delete a test to get green; change it only with a recorded reason.
- Seeds fixed; outputs reproducible. Record library versions with results.
- Statistical claims (e.g. localization error at −5 to −10 dB SNR, false-alarm rate) use many seeded trials and report the distribution, not one lucky run.

## Data policy

- Prefer synthetic data with known ground truth (generator code lives in the repo; data files are generated, not committed unless tiny).
- Every external dataset gets provenance + licence in `tests/fixtures/DATASETS.md` before use. The repo is public.
- Development data and blind evaluation data are separate directories (`data/blind_eval/` is git-ignored). Never tune or train on blind files; never read them in tests that run during development.

## Commands

```bash
./scripts/check.sh                      # works today: workflow validation + whichever toolchains exist
python3 scripts/validate_workflow.py    # works today
uv run pytest -q                        # (planned) backend tests
uv run ruff check . && uv run mypy src  # (planned) lint and types
npm --prefix frontend test              # (planned) Vitest
npm --prefix frontend run e2e           # (planned) Playwright
```

## Quality gates
Defined in `CLAUDE.md`. Results are recorded in `TEST_REPORT.md` with date, commit and commands.
