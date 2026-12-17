# Memory: Build Progress Log

> Every AI agent MUST read this file first before starting its Part, and append a structured pass entry at the end before finishing.
> Do not delete or rewrite earlier pass entries.

## Current Status
- **Active Part:** Part 1 completed (ready for Part 2)
- **Last Passing Commit:** Not initialized (no `.git` repository in workspace)
- **Ruff Check / Format:** `ruff check .` PASS; `ruff format --check order_routing tests` PASS (`ruff 0.17.7` flags a Python snippet in `rules.md` when run on `.`)
- **Pytest / Coverage:** `77 passed`, `100%` total branch coverage (`rules.py` not yet created — Part 2)
- **Known Issues / Blockers:** `data/*.csv`, `ASSIGNMENT.md`, `docs/DATA_DICTIONARY.md`, and `scripts/generate_sample_data.py` are not yet present in the workspace (needed starting Part 3).

## Decisions Locked
- Tech stack: Python 3.12 (CI matrix 3.11 + 3.12), FastAPI, Pydantic v2, stdlib `sqlite3` (WAL + `BEGIN IMMEDIATE` + partial unique indexes), pytest + pytest-cov + httpx, Ruff, GitHub Actions, Docker.
- Scoring rule: lower total score = better (`truck_cost` + `driver_cost` per `rules.md` Part III).
- Batch order: `express` before `standard`, then special equipment count desc, then payload fraction desc, then `order_id` asc.
- Error envelope: unified `{ "error": { "code", "message", "details", "request_id" } }`.
- Provided `data/*.csv`, `ASSIGNMENT.md`, `docs/DATA_DICTIONARY.md`, and `scripts/generate_sample_data.py` are NEVER edited.

## Pass Log

### Template (copy for each completed Part)
```markdown
### Pass N — Part X: <Title>
- **Date:** YYYY-MM-DD
- **Agent / Commit:** <commit message or hash>
- **Files Created / Modified:**
  - `path/to/file.py` — brief purpose
- **Verification Results:**
  - `ruff check .` — PASS / FAIL
  - `ruff format --check .` — PASS / FAIL
  - `pytest` — X passed, Y% total coverage, Z% `rules.py` coverage
- **Decisions / Deviations:** None (or describe why)
- **Next Step:** Start Part X+1
```


### Pass 1 — Part 0: Scaffold, Configs & Initial CI
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (no git repo initialized)
- **Files Created / Modified:**
  - `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `.gitignore`, `.dockerignore` — verbatim project configs from `Architecture.md` section 11
  - `.github/workflows/ci.yml` — initial CI with `lint` and `test` jobs
  - `order_routing/__init__.py`, `order_routing/{domain,ingest,db,services,api}/__init__.py`, `tests/__init__.py`, `tests/{unit,integration,api}/__init__.py` — package structure
  - `order_routing/constants.py` — business constants and `DEPOTS` from `rules.md` Part I
  - `order_routing/config.py` — frozen `Settings` dataclass with `Settings.from_env()`
- **Verification Results:**
  - `ruff check .` — PASS
  - `ruff format --check order_routing tests` — PASS (note: `ruff 0.17.7` flags code fences in `rules.md` when running `ruff format --check .`)
  - `pytest` — verified together with Part 1 (`77 passed`, `100%` branch coverage)
- **Decisions / Deviations:** Executed Part 0 alongside Part 1 because Part 1 modules (`geo.py`, `order_input.py`) and tooling (`pyproject.toml`, `constants.py`) depend on Part 0.
- **Next Step:** Part 1 (completed below)

### Pass 2 — Part 1: Domain Models, Geo & Shared Input Model
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (no git repo initialized)
- **Files Created / Modified:**
  - `order_routing/domain/models.py` — frozen dataclasses (`Depot`, `Truck`, `Driver`, `Order`, `FleetSnapshot`, `TripEstimate`, `RuleResult`, `ScoreBreakdown`, `CandidateEvaluation`, `RoutedDecision`, `UnroutableDecision`)
  - `order_routing/domain/geo.py` — `haversine_km` using `EARTH_RADIUS_KM = 6371.0`
  - `order_routing/domain/order_input.py` — strict Pydantic v2 `OrderIn` (`extra="forbid"`, `StrictBool`, finite positive load, coordinate bounds, `priority`, `to_domain()`, `canonical_dict()`, `payload_hash()`)
  - `tests/unit/test_geo.py` — unit tests for `haversine_km` (zero distance, symmetry, degree distance, HYD–DEL, antipodal points)
  - `tests/unit/test_order_input.py` — unit tests for `OrderIn` validation boundaries, missing/extra fields, strict booleans, non-finite numbers, and canonical `payload_hash()`
  - `tests/unit/test_models_and_config.py` — unit tests for `Settings.from_env()`, `ScoreBreakdown.total`, and `CandidateEvaluation.passed`
- **Verification Results:**
  - `ruff check .` — PASS
  - `ruff format --check order_routing tests` — PASS (18 files formatted)
  - `pytest --cov=order_routing --cov-branch --cov-report=term-missing` — 77 passed, 100% total branch coverage (`rules.py` pending Part 2)
- **Decisions / Deviations:** Added `tests/unit/test_models_and_config.py` to keep `config.py` and `models.py` helper properties at 100% branch coverage.
- **Next Step:** Start Part 2 (pure routing rules, scoring, explain, engine, batch order)
