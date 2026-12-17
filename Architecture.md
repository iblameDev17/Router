# Architecture: Order Routing API

> Read order for every AI agent: `memory.md` -> `rules.md` -> `Architecture.md` -> `design.md` -> `plan.md` (only your Part).
> This file explains WHAT we build with and WHY. `rules.md` is the business truth. `design.md` is the API/DB contract.

## 1. What we are building

A small web service for a delivery company (4 depots: DEL, BOM, BLR, HYD).
A caller sends an order. The service picks the best valid **driver + truck** pair, or explains exactly which rules blocked it.

Grading weights (every decision below is made to score on these):

| Area | Weight | How this architecture serves it |
|---|---|---|
| Correct routing rules + sensible choice | 30% | Rules are pure functions, one per rule, 100% coverage gate in CI. Scoring is explicit, deterministic, explained in every response. |
| API design / validation / errors | 20% | One error envelope, one validation model shared by API and CSV loader, no 500s for business outcomes. |
| Real-world behaviour (Part C) | 20% | SQLite with transactions + partial unique indexes + in-process lock, idempotency fingerprint, persisted state, data quarantine. |
| Code structure | 10% | Strict layering, pure domain, thin API. |
| Tests | 10% | Unit + integration + API + concurrency + golden dataset, enforced by CI. |
| README / communication | 10% | `design.md` decision log becomes the README "assumptions and decisions" section. |

## 2. Technology choices and justification

| Choice | Why (say this in the interview) | Rejected alternative |
|---|---|---|
| **Python 3.12** (CI also runs 3.11) | Task asks for ruff; fastest to write correct, readable domain code in a 4-6 hour budget; strong typing via hints + Pydantic. | Spring Boot: valid, but we would lose the ruff/pytest toolchain the brief for this build asked for. |
| **FastAPI** | Automatic request validation, OpenAPI docs at `/docs` (free documentation for reviewers), sync endpoints run in a threadpool so concurrency is real and testable. | Flask: no built-in validation/docs. Django: far too heavy. |
| **Pydantic v2** | Strict typing of input (`StrictBool`, `gt=0`, `extra="forbid"`), clear field-level errors, one model reused for CSV rows and API bodies. | Hand-written validators: more code, more bugs. |
| **SQLite (stdlib `sqlite3`), WAL mode** | Zero-ops, persistent across restarts (answers "Restart" question), real transactions (`BEGIN IMMEDIATE`) and **partial unique indexes** that make double-booking impossible at the DB level. | In-memory dicts: lose state on restart, weaker concurrency story. PostgreSQL: correct but needs infra; overkill for the scope (listed under "next steps"). |
| **Plain SQL, no ORM** | Few tables; explicit SQL shows DB skill (this is a DB and Systems Engineer role); no hidden queries. | SQLAlchemy: more dependencies and magic for little gain. |
| **pytest + pytest-cov + httpx** | Standard, fast, `TestClient` and `AsyncClient` for API and concurrency tests. | unittest: more boilerplate. |
| **Ruff (lint + format)** | One fast tool replaces flake8, isort, black, pyupgrade, bandit-lite. Runs in CI on every commit. | flake8+black+isort: 3 tools, slower. |
| **GitHub Actions** | Required. Jobs: lint, test matrix, API smoke test, Docker build. | n/a |
| **Docker (small)** | Shows deploy-ability and gives CI a "service really starts" check. | Skipping: weaker systems story. |
| **No mypy** (documented decision) | Type hints everywhere, but a strict type-check gate costs time the night before a deadline. Listed under "next steps". | Add later. |

Runtime dependencies are only: `fastapi`, `uvicorn`, `pydantic`. Do not add others.

## 3. Layered architecture and the dependency rule

```
          HTTP client
              |
   +----------v-----------+
   |  api/  (FastAPI)     |  routes, schemas, error handlers, middleware. NO business logic.
   +----------+-----------+
              |
   +----------v-----------+
   |  services/           |  orchestration: lock + transaction + idempotency + lifecycle.
   +----+-------------+---+
        |             |
+-------v------+  +---v-----------+
|  domain/     |  |  db/          |  domain = PURE logic (rules, scoring, engine, geo).
|  (pure)      |  |  (sqlite3)    |  db = connection, schema, repository, seed.
+-------^------+  +---------------+
        |
+-------+------+
|  ingest/     |  CSV loading + validation + quarantine + data-quality report.
+--------------+
```

**Import rules (enforced by review, and by a test in Part 8):**
- `domain/` imports only the standard library and `pydantic`. It never imports `db`, `services`, `api`, `ingest`, or `fastapi`.
- `ingest/` may import `domain/` only.
- `db/` may import `domain/` (for models) only.
- `services/` may import `domain/`, `db/`, `ingest/`.
- `api/` may import `services/` and `domain/` (models and errors). Never `db/` directly.

Why: the rules engine is testable without a database or web server, which is what lets us claim "100% of the rules are tested".

## 4. Repository layout (final target)

```
order-routing-api/
|-- .github/workflows/ci.yml
|-- .gitignore  .dockerignore  Dockerfile
|-- pyproject.toml  requirements.txt  requirements-dev.txt
|-- README.md                      <- OUR README (replaces the provided candidate README)
|-- ASSIGNMENT.md                  <- provided, do not edit
|-- docs/DATA_DICTIONARY.md        <- provided, do not edit
|-- Architecture.md  plan.md  rules.md  design.md  memory.md
|-- data/ {drivers,trucks,orders}.csv     <- provided, DO NOT EDIT (traps are intentional)
|-- scripts/
|   |-- generate_sample_data.py    <- provided, do not edit (excluded from ruff)
|   |-- validate_data.py           <- prints the data-quality report
|   |-- replay_orders.py           <- sends orders.csv rows to a running API
|   `-- smoke_test.py              <- used by CI (stdlib only)
|-- order_routing/
|   |-- __init__.py  main.py  config.py  constants.py  logging_setup.py
|   |-- domain/
|   |   |-- models.py       frozen dataclasses: Truck, Driver, Order, Depot, FleetSnapshot, TripEstimate...
|   |   |-- order_input.py  Pydantic OrderIn (shared by API and CSV loader) + to_domain()
|   |   |-- geo.py          haversine
|   |   |-- rules.py        R1..R8 as pure functions + registry + estimate_trip
|   |   |-- scoring.py      truck_cost, driver_cost, tie-breaks
|   |   |-- engine.py       decide(order, snapshot) -> Routed | Unroutable
|   |   |-- explain.py      reason text + unroutable funnel/blocking rules
|   |   `-- batch_order.py  processing order for batches
|   |-- ingest/
|   |   |-- csv_loader.py   parse + validate + quarantine
|   |   `-- report.py       DataQualityReport + fleet capability findings (+ prescreen in Part 8)
|   |-- db/
|   |   |-- connection.py   connect(), pragmas, immediate_tx()
|   |   |-- schema.py       DDL + schema version
|   |   |-- repository.py   all SQL lives here
|   |   `-- seed.py         first-start seeding, reseed flag
|   |-- services/
|   |   |-- routing_service.py     route_one, route_batch (lock + tx + idempotency)
|   |   |-- assignment_service.py  get/list/cancel/complete
|   |   `-- fleet_service.py       list drivers/trucks with availability
|   `-- api/
|       |-- schemas.py  errors.py  middleware.py  deps.py
|       `-- routes_health.py  routes_fleet.py  routes_orders.py  routes_assignments.py
`-- tests/
    |-- conftest.py  factories.py
    |-- unit/         test_geo, test_rules, test_rule_coverage_matrix, test_scoring, test_engine,
    |                 test_engine_golden, test_explain, test_batch_order, test_order_input, test_csv_loader
    |-- integration/  test_repository, test_seed_restart, test_routing_service, test_assignment_service,
    |                 test_concurrency_service, test_golden_batch_db, test_architecture_imports
    `-- api/          test_health, test_fleet, test_route, test_batch, test_assignments,
                      test_errors, test_idempotency, test_concurrency_api, test_data_quality
```

## 5. Runtime flows

### 5.1 Startup
1. `create_app(settings)` builds the FastAPI app; lifespan opens the DB, applies schema, and **seeds on first run only** (see 7).
2. Seeding runs the CSV loader: valid trucks/drivers are inserted, invalid rows are quarantined, findings are stored in `data_quality_findings`.
3. If zero valid trucks or zero valid drivers survive validation, startup fails fast with a clear message. A service with no fleet is worse than a crash.

### 5.2 `POST /orders/route`
```
validate body (OrderIn)  --invalid--> 400/422 error envelope
  -> acquire service lock (threading.RLock)
     -> BEGIN IMMEDIATE (SQLite write lock)
        -> live assignment for order_id?   same fingerprint -> 200 replay;  different -> 409
        -> load snapshot (fleet + open reservations)
        -> engine.decide(order, snapshot)
           Unroutable -> record event, COMMIT, 422 ORDER_UNROUTABLE (with blocking rules)
           Routed     -> INSERT assignment (partial unique indexes guard), event, COMMIT, 201
```

### 5.3 `POST /orders/route-batch`
Validate each item individually, reject duplicates inside the batch, order the valid orders (`rules.md` Part IV), then route them **one by one under one lock hold**, each in its own transaction. Response lists results in input order and carries a summary. A bad item never fails the batch.

### 5.4 Cancel / Complete
`DELETE /assignments/{order_id}`: ACTIVE -> CANCELLED (frees truck and driver, adds no hours).
`POST /assignments/{order_id}/complete`: ACTIVE -> COMPLETED (frees them, adds trip hours to the driver). Both are idempotent for repeats; illegal transitions return 409.

## 6. Concurrency and consistency model (three layers of defence)

1. **In-process lock** (`threading.RLock` in `RoutingService`): serialises the "read state -> decide -> reserve" critical section so two threads never decide on the same stale snapshot.
2. **SQLite `BEGIN IMMEDIATE`** transaction: takes the write lock up front, so even separate processes (e.g. `uvicorn --workers 2`) cannot interleave a read-decide-write.
3. **Partial unique indexes** (`design.md` section 3): the database itself refuses a second ACTIVE assignment for the same truck, driver, or live order. If layers 1 and 2 were ever bypassed, the insert fails with `IntegrityError`, the transaction rolls back, and the service retries the decision (max 3 attempts) before returning `503 SERVICE_BUSY`.

Reads use short-lived connections; WAL mode lets reads proceed while a write is in progress.

## 7. Persistence and restart behaviour

- State (fleet, assignments, events, data-quality findings) lives in one SQLite file (`ORDER_ROUTING_DB_PATH`, default `var/routing.db`).
- **On restart nothing is lost.** The service does not reseed if the DB already exists, so open assignments and driver hours survive.
- `ORDER_ROUTING_RESEED=true` drops and rebuilds from CSV. Dev only; it destroys assignments. It is logged loudly.
- The provided CSV files are the **starting state**, as the data dictionary says. After seeding, the DB is the source of truth.

## 8. Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ORDER_ROUTING_DB_PATH` | `var/routing.db` | SQLite file |
| `ORDER_ROUTING_DATA_DIR` | `data` | folder with the three CSVs |
| `ORDER_ROUTING_RESEED` | `false` | wipe and reseed at startup |
| `ORDER_ROUTING_MAX_BATCH_SIZE` | `100` | max orders per batch call |
| `ORDER_ROUTING_BUSY_TIMEOUT_MS` | `5000` | SQLite lock wait |
| `ORDER_ROUTING_LOG_LEVEL` | `INFO` | logging level |

`config.py` exposes a frozen `Settings` dataclass with `Settings.from_env()`. Business constants (9 h, 40 km/h, 100 km, 7500 kg, weights) are NOT env vars; they live in `constants.py` so behaviour is reproducible.

## 9. Observability

- `X-Request-ID` header on every response (generated if the client sends none), included in every error body and log line.
- One structured log line per request (method, path, status, duration ms, request id) and per routing decision (order id, outcome, truck, driver).
- `GET /health` (DB ping), `GET /data-quality` (what was wrong with the CSVs and what was quarantined).
- Business outcomes (unroutable, validation) are logged at INFO/WARNING; only real bugs log at ERROR with a stack trace. Stack traces never reach the client.

## 10. Testing architecture

| Layer | Folder | What it proves | Speed |
|---|---|---|---|
| Unit | `tests/unit` | every rule (pass, fail, boundary), scoring, engine, batch order, loader, input validation | ms |
| Integration | `tests/integration` | repository SQL, seed/restart, routing service, lifecycle, concurrency, golden dataset on a real temp DB | s |
| API | `tests/api` | every endpoint, status codes, error envelope, idempotency, parallel requests | s |

Quality gates (all enforced in CI):
- `ruff check .` and `ruff format --check .` clean.
- All tests pass on Python 3.11 and 3.12.
- Total coverage >= 90% (branch coverage on).
- **`order_routing/domain/rules.py` coverage == 100%** (the "rules 100% checked" requirement).
- `tests/unit/test_rule_coverage_matrix.py` fails if any rule code lacks a pass case, a fail case, or (where applicable) a boundary case.
- Golden tests pin the reference outcomes of the provided dataset (`rules.md` Part VIII).

Test data rules: no network, no reliance on the working directory (use `tmp_path` DBs, never `:memory:` across connections), no sleeping, deterministic.

## 11. Verbatim config files (copy exactly)

### 11.1 `pyproject.toml`
```toml
[project]
name = "order-routing-api"
version = "1.0.0"
description = "Routes delivery orders to the best valid driver and truck pair"
requires-python = ">=3.11"

[tool.ruff]
line-length = 100
target-version = "py311"
extend-exclude = ["scripts/generate_sample_data.py", "var"]

[tool.ruff.lint]
select = ["E", "W", "F", "I", "N", "UP", "B", "C4", "SIM", "PIE", "PT", "RET", "RUF", "S", "T20", "DTZ"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "S105", "S106"]
"scripts/**" = ["T20", "S310"]

[tool.ruff.lint.flake8-bugbear]
extend-immutable-calls = ["fastapi.Depends", "fastapi.Query", "fastapi.Path", "fastapi.Body"]

[tool.ruff.format]
quote-style = "double"

[tool.pytest.ini_options]
minversion = "8.0"
testpaths = ["tests"]
pythonpath = ["."]
addopts = "-ra --strict-markers --strict-config"
markers = [
  "concurrency: tests that fire parallel requests",
  "golden: tests pinned to the reference outcomes of the provided CSV data",
]

[tool.coverage.run]
source = ["order_routing"]
branch = true

[tool.coverage.report]
show_missing = true
exclude_lines = ["pragma: no cover", "if __name__ == .__main__.:", "raise NotImplementedError"]
```

### 11.2 `requirements.txt`
```
fastapi>=0.115,<1.0
uvicorn>=0.30,<1.0
pydantic>=2.7,<3.0
```

### 11.3 `requirements-dev.txt`
```
-r requirements.txt
pytest>=8.2,<9.0
pytest-cov>=5.0,<7.0
httpx>=0.27,<1.0
ruff>=0.6,<1.0
```

### 11.4 `.gitignore`
```
__pycache__/
*.py[cod]
.venv/
venv/
var/
*.db
*.db-wal
*.db-shm
.coverage
coverage.xml
htmlcov/
.pytest_cache/
.ruff_cache/
.idea/
.vscode/
.env
```

### 11.5 `.dockerignore`
```
.git
.github
.venv
var
tests
__pycache__
*.md
.ruff_cache
.pytest_cache
```
(Keep `data/` in the image: the first start seeds from it.)

### 11.6 `Dockerfile`
```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    ORDER_ROUTING_DB_PATH=/app/state/routing.db ORDER_ROUTING_DATA_DIR=/app/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY order_routing ./order_routing
COPY data ./data
RUN useradd --system --uid 10001 app && mkdir -p /app/state && chown -R app /app/state
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s CMD \
  python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "order_routing.main:app", "--host", "0.0.0.0", "--port", "8000"]
```
Runs as a non-root user. Single worker by default (correctness does not depend on it, see section 6).

### 11.7 `.github/workflows/ci.yml` (final form; Part 0 adds only `lint` and `test`, Part 9 adds `smoke` and `docker`)
```yaml
name: CI

on:
  push:
    branches: ["**"]
  pull_request:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  lint:
    name: Lint and format (ruff)
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements-dev.txt
      - run: pip install -r requirements-dev.txt
      - name: Ruff lint
        run: ruff check . --output-format=github
      - name: Ruff format check
        run: ruff format --check .

  test:
    name: Tests (Python ${{ matrix.python-version }})
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
          cache-dependency-path: requirements-dev.txt
      - run: pip install -r requirements-dev.txt
      - name: Run tests with coverage
        run: pytest --cov=order_routing --cov-branch --cov-report=term-missing --cov-report=xml --cov-fail-under=90
      - name: Enforce 100 percent coverage on the routing rules
        run: coverage report --include="order_routing/domain/rules.py" --fail-under=100
      - name: Upload coverage report
        if: matrix.python-version == '3.12'
        uses: actions/upload-artifact@v4
        with:
          name: coverage-xml
          path: coverage.xml

  smoke:   # added in Part 9
    name: API smoke test
    needs: [lint, test]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements.txt
      - run: pip install -r requirements.txt
      - name: Start the service and call it
        env:
          ORDER_ROUTING_DB_PATH: ${{ runner.temp }}/smoke.db
        run: |
          python -m uvicorn order_routing.main:app --port 8000 &
          echo $! > "$RUNNER_TEMP/uvicorn.pid"
          trap 'kill $(cat "$RUNNER_TEMP/uvicorn.pid")' EXIT
          python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --wait 30

  docker:  # added in Part 9
    name: Docker build and run
    needs: [lint, test]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build image
        run: docker build -t order-routing-api:ci .
      - name: Run container and smoke test it
        run: |
          docker run -d --name api -p 8000:8000 order-routing-api:ci
          trap 'docker logs api; docker rm -f api' EXIT
          python3 scripts/smoke_test.py --base-url http://127.0.0.1:8000 --wait 40
```

Why each CI decision: `concurrency` cancels superseded runs; `permissions: contents: read` is least privilege; matrix proves 3.11 and 3.12; coverage XML is archived; the 100% rules gate is a separate step so a failure message is unambiguous; smoke and docker prove "the service starts with the commands in the README" (a checklist item in the provided README).

## 12. Explicit non-goals (say "I did not do X because Y")

- No authentication (internal dispatcher API; would add API keys or OAuth in production).
- No optimal global assignment across a batch (Hungarian/min-cost matching). We use a documented greedy order. Listed under "next steps".
- No real road distances or traffic (the brief mandates haversine at 40 km/h).
- No multi-stop routes, time windows, or return-to-depot modelling. After completion, driver and truck are treated as back at their home depot (assumption).
- No PostgreSQL, no migrations framework (a `schema_meta` version row is enough here).
