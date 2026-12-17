# Plan: Order Routing API (Part-by-Part Build Prompts)

> Read order for every AI agent: `memory.md` -> `rules.md` -> `Architecture.md` -> `design.md` -> `plan.md` (only your Part).
> Build **one Part at a time**. After every Part: run `ruff check .`, `ruff format --check .`, and `pytest`; update `memory.md`; make one clean git commit.

## Progress Checklist
- [x] Part 0: Repo scaffold, configs, and CI (`lint` + `test`)
- [x] Part 1: Domain models, `geo.py`, `constants.py`, and shared `OrderIn`
- [x] Part 2: Pure routing rules (`R1`–`R8`), scoring, engine, explain, and batch order (100% rule coverage)
- [x] Part 3: CSV loader, quarantine, data-quality report, and `scripts/validate_data.py`
- [x] Part 4: SQLite connection, schema, repository, and idempotent seeding
- [x] Part 5: Services (`RoutingService`, `AssignmentService`, `FleetService`) with lock + transactions + lifecycle
- [x] Part 6: FastAPI app, routes, error envelope, middleware, and API tests
- [x] Part 7: Concurrency tests, idempotency edge cases, and golden DB batch tests
- [x] Part 8: Architecture import-boundary test + full `data/orders.csv` verification
- [x] Part 9: `Dockerfile`, `scripts/smoke_test.py`, `scripts/replay_orders.py`, CI `smoke` + `docker` jobs, final `README.md`

---

### Part 0 — Scaffold, Configs & Initial CI
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 0 of `plan.md`.
> Create the verbatim config files from `Architecture.md` section 11: `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `.gitignore`, `.dockerignore`, and `.github/workflows/ci.yml` (with `lint` and `test` jobs only for now).
> Create empty package `__init__.py` files for `order_routing/`, `order_routing/domain/`, `order_routing/ingest/`, `order_routing/db/`, `order_routing/services/`, `order_routing/api/`, plus `tests/{unit,integration,api}/`.
> Add `order_routing/config.py` (`Settings.from_env()`) and `order_routing/constants.py` (exact values from `rules.md` Part I).
> Do not modify `data/*.csv`, `ASSIGNMENT.md`, `docs/DATA_DICTIONARY.md`, or `scripts/generate_sample_data.py`.
> Verify `ruff check .` passes and record your pass in `memory.md`.

### Part 1 — Domain Models, Geo & Shared Input Model
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 1 of `plan.md`.
> Implement `order_routing/domain/models.py` (frozen dataclasses: `Depot`, `Truck`, `Driver`, `Order`, `FleetSnapshot`, `TripEstimate`, `RuleResult`, `ScoreBreakdown`, `CandidateEvaluation`, `RoutedDecision`, `UnroutableDecision`), `order_routing/domain/geo.py` (`haversine_km`), and `order_routing/domain/order_input.py` (`OrderIn` Pydantic v2 model with `extra="forbid"`, `StrictBool`, finite positive `weight_kg`/`volume_m3`, lat/lon bounds, `priority: Literal["express", "standard"]`, `to_domain()`, and canonical `payload_hash()`).
> Write unit tests in `tests/unit/test_geo.py` and `tests/unit/test_order_input.py` covering boundaries, missing fields, zero/negative weights, bad coords, string booleans rejected on API, and extra fields rejected.
> Run `ruff check .`, `ruff format --check .`, and `pytest`. Update `memory.md`.

### Part 2 — Pure Routing Rules, Scoring, Engine, Explain & Batch Order
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 2 of `plan.md`.
> Implement pure domain modules (stdlib + pydantic only):
> - `order_routing/domain/rules.py`: `R1`..`R8` as pure functions + `estimate_trip` + registry
> - `order_routing/domain/scoring.py`: exact formula and tie-breaks from `rules.md` Part III
> - `order_routing/domain/explain.py`: human-readable reason text and unroutable funnel from `rules.md` Part V
> - `order_routing/domain/engine.py`: `decide(order, snapshot) -> RoutedDecision | UnroutableDecision`
> - `order_routing/domain/batch_order.py`: exact sort key from `rules.md` Part IV
> Write unit tests in `tests/unit/test_rules.py`, `test_rule_coverage_matrix.py`, `test_scoring.py`, `test_engine.py`, `test_engine_golden.py`, `test_explain.py`, and `test_batch_order.py`.
> Enforce **100% branch coverage on `order_routing/domain/rules.py`** via `coverage report --include="order_routing/domain/rules.py" --fail-under=100`.
> Update `memory.md`.

### Part 3 — CSV Loader, Quarantine & Data-Quality Report
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 3 of `plan.md`.
> Implement `order_routing/ingest/csv_loader.py` and `order_routing/ingest/report.py` reusing `OrderIn` and strict CSV boolean parsing (`"true"`/`"false"`). Quarantine invalid rows and duplicate IDs without silently dropping them, and record INFO/WARNING findings for maintenance trucks (`T004`, `T011`), off-duty drivers (`D001`, `D002`), drivers at `8.5h`, duplicate driver names, and BOM's zero on-duty hazmat drivers.
> Add `scripts/validate_data.py` to print a readable data-quality report for the provided CSVs.
> Write `tests/unit/test_csv_loader.py` and verify it catches every known trap listed in `rules.md` Part VII.
> Run ruff + pytest and update `memory.md`.

### Part 4 — SQLite Layer & First-Start Seeding
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 4 of `plan.md`.
> Implement `order_routing/db/connection.py` (WAL, `foreign_keys=ON`, `busy_timeout`, `immediate_tx()`), `order_routing/db/schema.py` (exact DDL and partial unique indexes from `design.md` section 3), `order_routing/db/repository.py` (all SQL lives here), and `order_routing/db/seed.py` (first-start seed only; `ORDER_ROUTING_RESEED=true` wipes and reseeds loudly; fail fast if 0 valid trucks or 0 valid drivers survive).
> Write `tests/integration/test_repository.py` and `tests/integration/test_seed_restart.py` using `tmp_path` SQLite files (prove restart preserves assignments and driver hours, and partial unique indexes reject double-booking).
> Run ruff + pytest and update `memory.md`.

### Part 5 — Services Layer (Lock + Transactions + Idempotency + Lifecycle)
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 5 of `plan.md`.
> Implement `order_routing/services/routing_service.py` (`route_one`, `route_batch` with `threading.RLock`, `BEGIN IMMEDIATE`, `IntegrityError` retry up to 3 attempts -> `503 SERVICE_BUSY`, idempotency fingerprint check -> replay or `409`), `assignment_service.py` (`get`, `list`, `cancel`, `complete` with exact state machine from `design.md` section 5), and `fleet_service.py` (`list_drivers`, `list_trucks` with availability).
> Write `tests/integration/test_routing_service.py` and `tests/integration/test_assignment_service.py`.
> Run ruff + pytest and update `memory.md`.

### Part 6 — FastAPI Layer, Error Envelope & API Tests
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 6 of `plan.md`.
> Implement `order_routing/logging_setup.py`, `order_routing/api/schemas.py`, `errors.py` (unified error envelope from `design.md` section 1), `middleware.py` (`X-Request-ID` + structured request log line), `deps.py`, `routes_health.py`, `routes_fleet.py`, `routes_orders.py`, `routes_assignments.py`, and `order_routing/main.py` (`create_app` + lifespan).
> Write API tests in `tests/api/test_health.py`, `test_fleet.py`, `test_route.py`, `test_batch.py`, `test_assignments.py`, `test_errors.py`, `test_idempotency.py`, and `test_data_quality.py`.
> Run ruff + pytest and update `memory.md`.

### Part 7 — Concurrency & Golden Dataset Integration Tests
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 7 of `plan.md`.
> Write `tests/integration/test_concurrency_service.py`, `tests/api/test_concurrency_api.py` (parallel `ThreadPoolExecutor` firing same `order_id` and competing different orders — prove zero double-bookings), and `tests/integration/test_golden_batch_db.py` (pinning the full `orders.csv` batch result: 16 routed, 12 unroutable, 2 quarantined).
> Run ruff + pytest and update `memory.md`.

### Part 8 — Architecture Boundary Guard
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 8 of `plan.md`.
> Write `tests/integration/test_architecture_imports.py` using `ast` to enforce the import dependency rules from `Architecture.md` section 3 (`domain` never imports `db`/`services`/`api`/`ingest`/`fastapi`; `api` never imports `db`; `db` and `ingest` only import `domain`).
> Confirm total branch coverage >= 90% and `rules.py` coverage == 100%. Update `memory.md`.

### Part 9 — Docker, Smoke/Replay Scripts, Final CI & README
**Prompt for AI agent:**
> Read `memory.md`, `rules.md`, `Architecture.md`, `design.md`, and Part 9 of `plan.md`.
> Add `Dockerfile` (exact copy from `Architecture.md` section 11.6), `scripts/smoke_test.py` (stdlib only, tests `/health`, `/data-quality`, route, replay, unroutable, cancel), `scripts/replay_orders.py` (sends `data/orders.csv` to a running API and prints a clean summary table), and add the `smoke` and `docker` jobs to `.github/workflows/ci.yml`.
> Replace `README.md` with our polished submission README covering: setup & run commands, `curl` examples for every endpoint, scoring rule & justification, batch order, real-world behaviour (Part C answers), CSV data traps found, assumptions, and what I would do next.
> Run ruff + full pytest with coverage gates and update `memory.md`.
