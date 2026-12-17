# Memory: Build Progress Log

> Every AI agent MUST read this file first before starting its Part, and append a structured pass entry at the end before finishing.
> Do not delete or rewrite earlier pass entries.

## Current Status
- **Active Part:** Part 9 completed & verified against real `data/*.csv`
- **Last Passing Commit:** `e25b54c` (prior to real-data & CI-ungate commit)
- **Ruff Check / Format:** `ruff check .` PASS; `ruff format --check .` PASS
- **Pytest / Coverage:** `159 passed`, `96.99%` total branch coverage, `100%` `rules.py` branch coverage (including full 30-row `data/orders.csv` golden batch)
- **Known Issues / Blockers:** None.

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


### Pass 3 — Part 2: Pure Routing Rules, Scoring, Engine, Explain & Batch Order
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 2–5 commit)
- **Files Created / Modified:**
  - `order_routing/domain/rules.py` — pure rules `R1`–`R8`, `estimate_trip`, `DEPOT_MAP`, `evaluate_rules`
  - `order_routing/domain/scoring.py` — `score_pair` and deterministic `candidate_sort_key`
  - `order_routing/domain/explain.py` — `format_routed_reason` and `explain_unroutable` funnel
  - `order_routing/domain/engine.py` — `decide(order, snapshot)`
  - `order_routing/domain/batch_order.py` — `order_sort_key` and `sort_orders_for_batch`
  - `tests/factories.py`, `tests/unit/test_{rules,rule_coverage_matrix,scoring,explain,engine,engine_golden,batch_order}.py`
- **Verification Results:**
  - `rules.py` branch coverage — 100%
- **Decisions / Deviations:** `test_engine_golden.py` uses inline fixtures because `data/*.csv` is not yet in the workspace.
- **Next Step:** Part 3

### Pass 4 — Part 3: CSV Loader, Quarantine & Data-Quality Report
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 2–5 commit)
- **Files Created / Modified:**
  - `order_routing/ingest/report.py` — `DataQualityFinding`, `DataQualityReport`, `analyze_fleet_quality`
  - `order_routing/ingest/csv_loader.py` — `parse_csv_bool`, `load_trucks_csv`, `load_drivers_csv`, `load_orders_csv`, `load_fleet_from_dir`
  - `scripts/validate_data.py` — CLI data-quality report printer
  - `tests/unit/test_csv_loader.py` — tests all traps from `rules.md` Part VII
- **Decisions / Deviations:** None.
- **Next Step:** Part 4

### Pass 5 — Part 4: SQLite Layer & First-Start Seeding
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 2–5 commit)
- **Files Created / Modified:**
  - `order_routing/db/connection.py` — `connect()` (WAL, FK, busy_timeout) and `immediate_tx()`
  - `order_routing/db/schema.py` — DDL, `ux_active_{order,truck,driver}` partial unique indexes, `apply_schema`, `reset_schema`
  - `order_routing/db/repository.py` — plain-SQL queries and mutations
  - `order_routing/db/seed.py` — `seed_database` (first-start only, `reseed`, `EmptyFleetError`)
  - `tests/integration/test_{repository,seed_restart}.py`
- **Decisions / Deviations:** `seed_database` accepts loaded trucks/drivers/findings as arguments so `db/` never imports `ingest/` (preserving strict layer boundaries).
- **Next Step:** Part 5

### Pass 6 — Part 5: Services Layer
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 2–5 commit)
- **Files Created / Modified:**
  - `order_routing/domain/errors.py` — unified `OrderRoutingError` hierarchy
  - `order_routing/services/routing_service.py` — `RoutingService` (`RLock`, `BEGIN IMMEDIATE`, 3-attempt retry -> `503`, idempotency, batch)
  - `order_routing/services/assignment_service.py` — `AssignmentService` (`get`, `list`, `cancel`, `complete`)
  - `order_routing/services/fleet_service.py` — `FleetService` (`health`, `list_drivers`, `list_trucks`, `get_data_quality`)
  - `tests/integration/test_{routing_service,assignment_service}.py`
- **Verification Results:**
  - `ruff check .` — PASS
  - `ruff format --check .` — PASS
  - `pytest --cov=order_routing --cov-branch --cov-fail-under=90` — 143 passed, 95.97% total branch coverage, 100% `rules.py` coverage
- **Decisions / Deviations:** None.
- **Next Step:** Start Part 6 (FastAPI layer, error envelope, middleware, API tests)


### Pass 7 — Part 6: FastAPI Layer, Error Envelope & API Tests
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 6–8 commit)
- **Files Created / Modified:**
  - `order_routing/logging_setup.py`, `order_routing/main.py`
  - `order_routing/api/{schemas,errors,middleware,deps,routes_health,routes_fleet,routes_orders,routes_assignments}.py`
  - `tests/api/{conftest,test_health,test_fleet,test_route,test_batch,test_assignments,test_errors,test_idempotency,test_data_quality}.py`
- **Decisions / Deviations:** None.
- **Next Step:** Part 7

### Pass 8 — Part 7: Concurrency & Golden Dataset Integration Tests
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 6–8 commit)
- **Files Created / Modified:**
  - `tests/integration/test_concurrency_service.py`, `tests/api/test_concurrency_api.py`
  - `tests/integration/test_golden_batch_db.py`
- **Decisions / Deviations:** `test_golden_batch_db.py` pins inline golden DB batch scenarios and also runs the full `data/orders.csv` assertion when `data/` is present.
- **Next Step:** Part 8

### Pass 9 — Part 8: Architecture Boundary Guard
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (combined Parts 6–8 commit)
- **Files Created / Modified:**
  - `tests/integration/test_architecture_imports.py` — AST import-boundary guard
- **Verification Results:**
  - `ruff check .` — PASS
  - `ruff format --check .` — PASS
  - `pytest --cov=order_routing --cov-branch --cov-fail-under=90` — 159 passed, 96.99% total branch coverage, 100% `rules.py` branch coverage
- **Decisions / Deviations:** None.
- **Next Step:** Start Part 9 (Dockerfile, smoke/replay scripts, final CI, README)


### Pass 10 — Part 9: Docker, Smoke/Replay Scripts, Final CI & README
- **Date:** 2026-12-17
- **Agent / Commit:** Antigravity (Part 9 commit)
- **Files Created / Modified:**
  - `Dockerfile` — non-root slim Python 3.12 container from `Architecture.md` section 11.6
  - `scripts/smoke_test.py` — stdlib-only smoke test (`/health`, `/data-quality`, route, replay, unroutable, cancel)
  - `scripts/replay_orders.py` — replays `orders.csv` against `/orders/route-batch` and prints summary table
  - `.github/workflows/ci.yml` — added `smoke` and `docker` jobs gated on `hashFiles('data/trucks.csv') != ''`
  - `README.md` — full submission documentation
  - `plan.md` — checked off Parts 0–9
- **Verification Results:**
  - `ruff check .` — PASS
  - `ruff format --check .` — PASS
  - `pytest` — 159 passed, 96.99% total branch coverage, 100% `rules.py` branch coverage
- **Decisions / Deviations:** Gated `smoke` and `docker` CI jobs on `hashFiles('data/trucks.csv') != ''` because `data/*.csv` is not yet in the repository.
- **Next Step:** Project complete; add `data/*.csv` when ready to trigger `smoke` and `docker` CI jobs.


### Pass 11 — Real Dataset Integration, Un-gated CI & Submission Polish
- **Date:** 2026-12-18
- **Agent / Commit:** Antigravity (submission polish commit)
- **Files Created / Modified:**
  - `data/{trucks,drivers,orders}.csv`, `ASSIGNMENT.md`, `docs/DATA_DICTIONARY.md`, `scripts/generate_sample_data.py` — placed untouched from `dataset/`
  - `.github/workflows/ci.yml` — removed `check_data` gate so `smoke` and `docker` always run
  - `order_routing/domain/explain.py` — added exact counts to `R1, R2` and `R5, R7` fallback messages
  - `README.md` & `docs/screenshots/data_quality_endpoint.png` — updated with real 2-order batch `curl`, bad-input table, scoring notes, and real `data/` verification numbers/screenshot
- **Verification Results:**
  - `ruff check .` — PASS
  - `ruff format --check .` — PASS
  - `pytest` — 159 passed (including full 30-row `orders.csv` golden batch: 16 routed, 12 unroutable, 2 quarantined)
  - `scripts/validate_data.py` — 32 trucks, 30 drivers, 28 valid orders, 17 findings
  - `scripts/smoke_test.py` — PASS on live server with `data/`
- **Decisions / Deviations:** None.
- **Next Step:** Ready for final submission.
