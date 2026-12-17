# Order Routing API

A FastAPI + SQLite web service that routes delivery orders across 4 depots (`DEL`, `BOM`, `BLR`, `HYD`) to the lowest-cost valid `(truck, driver)` pair—or explains the exact routing rules that blocked the order.

---

## 1. Setup & Run Commands

### Local Development
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

# Validate CSV fleet/orders data quality
python scripts/validate_data.py --data-dir data

# Start the API server (OpenAPI docs at http://127.0.0.1:8000/docs)
uvicorn order_routing.main:app --host 127.0.0.1 --port 8000
```

### Tests & Lint
```bash
ruff check .
ruff format --check .
pytest --cov=order_routing --cov-branch --cov-report=term-missing --cov-fail-under=90
coverage report --include="order_routing/domain/rules.py" --fail-under=100
```

### Docker
```bash
docker build -t order-routing-api .
docker run -d --name order-routing -p 8000:8000 order-routing-api
python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --wait 30
```

> I would usually never disclose environment variables, but this README includes them for evaluation purposes.

### Environment Variables
| Variable | Default | Meaning |
|---|---|---|
| `ORDER_ROUTING_DB_PATH` | `var/routing.db` | SQLite database file |
| `ORDER_ROUTING_DATA_DIR` | `data` | Directory containing `trucks.csv`, `drivers.csv` |
| `ORDER_ROUTING_RESEED` | `false` | Wipe and reseed from CSV on startup (dev only) |
| `ORDER_ROUTING_MAX_BATCH_SIZE` | `100` | Maximum orders per `/orders/route-batch` request |
| `ORDER_ROUTING_BUSY_TIMEOUT_MS` | `5000` | SQLite busy lock wait timeout |
| `ORDER_ROUTING_LOG_LEVEL` | `INFO` | Logging level |

---

## 2. API Examples (`curl`)

### Health & Data Quality
```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/data-quality
```

### Fleet Inspection
```bash
curl "http://127.0.0.1:8000/drivers?depot=BOM&available_only=true"
curl "http://127.0.0.1:8000/trucks?depot=DEL&available_only=true"
```

### Route Single Order (`201` new / `200` idempotent replay / `422` unroutable)
```bash
curl -X POST http://127.0.0.1:8000/orders/route \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "O0002",
    "customer": "Acme Corp",
    "pickup_lat": 19.0760,
    "pickup_lon": 72.8777,
    "drop_lat": 19.2183,
    "drop_lon": 72.9781,
    "weight_kg": 1000.0,
    "volume_m3": 5.0,
    "temp_controlled": false,
    "hazmat": false,
    "priority": "standard"
  }'
```

### Route Batch
```bash
curl -X POST http://127.0.0.1:8000/orders/route-batch \
  -H "Content-Type: application/json" \
  -d '{
    "orders": [
      {
        "order_id": "O0001",
        "customer": "Customer 13",
        "pickup_lat": 19.0760,
        "pickup_lon": 72.8777,
        "drop_lat": 19.2183,
        "drop_lon": 72.9781,
        "weight_kg": 1200.0,
        "volume_m3": 6.0,
        "temp_controlled": true,
        "hazmat": false,
        "priority": "express"
      },
      {
        "order_id": "O0002",
        "customer": "Customer 04",
        "pickup_lat": 19.0896,
        "pickup_lon": 72.8656,
        "drop_lat": 19.1136,
        "drop_lon": 72.8697,
        "weight_kg": 800.0,
        "volume_m3": 4.0,
        "temp_controlled": false,
        "hazmat": false,
        "priority": "standard"
      }
    ]
  }'
```

### Bad-Input Handling Examples
| Bad Input | HTTP | `error.code` | Behaviour |
|---|---|---|---|
| `weight_kg: 0` or `-5` | `422` | `VALIDATION_ERROR` | Rejected (`gt=0.0`); quarantined in CSV/batch |
| Missing required field (e.g. `priority`) | `422` | `VALIDATION_ERROR` | Field-level error in `details.errors` |
| Unknown `priority: "urgent"` | `422` | `VALIDATION_ERROR` | Only `"express"` or `"standard"` allowed |
| Out-of-bounds coords (`pickup_lat: 95`) | `422` | `VALIDATION_ERROR` | Latitude `[-90, 90]`, longitude `[-180, 180]` |
| Unknown extra JSON key | `422` | `VALIDATION_ERROR` | Rejected via `extra="forbid"` |
| Malformed JSON syntax | `400` | `BAD_REQUEST` | Unified error envelope with `X-Request-ID` |

### Assignment Lifecycle
```bash
curl "http://127.0.0.1:8000/assignments?status=ACTIVE"
curl http://127.0.0.1:8000/assignments/O0002
curl -X POST http://127.0.0.1:8000/assignments/O0002/complete
curl -X DELETE http://127.0.0.1:8000/assignments/O0002
```

All `4xx`/`5xx` responses use the unified error envelope (`{"error": {"code", "message", "details", "request_id"}}`) and every response includes `X-Request-ID`.

---

## 3. Routing Rules, Scoring & Batch Order

### Hard Rules (`R1`–`R8`)
- **R1 (Availability):** `truck.status == "available"`, `driver.on_duty == True`, and neither is in an `ACTIVE` assignment.
- **R2 (Capacity):** `truck.capacity_kg >= order.weight_kg` and `truck.capacity_m3 >= order.volume_m3`.
- **R3 (Refrigeration):** `not order.temp_controlled or truck.refrigerated`.
- **R4 (Hazmat):** `not order.hazmat or (truck.hazmat_approved and driver.hazmat_certified)`.
- **R5 (Licence class):** `truck.gvw_kg <= 7500 or driver.licence_class == "HMV"`.
- **R6 (Same depot):** `truck.depot == driver.depot`.
- **R7 (Driving hours):** `driver.hours_driven_today + estimated_hours <= 9.0`, where `estimated_hours = (depot_to_pickup_km + pickup_to_drop_km) / 40.0 + 0.5`.
- **R8 (Pickup radius):** `depot_to_pickup_km <= 100.0` (haversine distance, `R = 6371.0 km`).

### Scoring Rule (Lower Total Cost = Better)
- **Truck cost:** penalizes low utilization (`30 * (1 - utilization)`), oversized trucks (`25 * capacity_kg / 7000`), wasting scarce capabilities (`+25` reefer, `+15` hazmat when not needed), and deadhead distance (`10 * depot_to_pickup_km / 100`).
- **Driver cost:** prioritizes high-rated drivers (`20 * (5 - rating)` for `express` vs `5 * (5 - rating)` for `standard`), preserves scarce certifications (`+20` hazmat, `+8` HMV on light truck), and balances shift hours (`8 * hours_driven_today / 9`).
- **Deterministic tie-breaks:** `(round(total, 6), round(truck_cost, 6), round(driver_cost, 6), truck_id, driver_id)`.

### Batch Processing Order
Valid orders in `/orders/route-batch` are routed sequentially under one lock hold in priority order:
1. `express` before `standard`
2. Special equipment count (`temp_controlled + hazmat`) descending
3. Payload fraction (`max(weight_kg / 7000, volume_m3 / 38)`) descending
4. `order_id` ascending

Results are returned in the original input order alongside a batch summary.

---

## 4. Real-World Behaviour (Part C)

1. **Concurrency & No Double-Booking (3-layer defence):**
   - In-process `threading.RLock` in `RoutingService` serializes read-decide-reserve.
   - SQLite `BEGIN IMMEDIATE` acquires the write lock up front across worker processes.
   - Partial unique indexes (`ux_active_order`, `ux_active_truck`, `ux_active_driver` where `status = 'ACTIVE'`) enforce uniqueness at the DB level, with up to 3 retries on conflict before `503 SERVICE_BUSY`.
2. **Idempotency:** SHA-256 of canonical `OrderIn` JSON. Repeating `POST /orders/route` with the same `order_id` and payload returns `200` with `replayed: true`; a different payload for an `ACTIVE` order returns `409 IDEMPOTENCY_CONFLICT`.
3. **Persistence Across Restarts:** SQLite WAL-mode file (`var/routing.db`) preserves open assignments and driver hours across restarts; seeding runs on first start only unless `ORDER_ROUTING_RESEED=true`.
4. **Data Quarantine:** Invalid or duplicate CSV rows are quarantined and recorded in `data_quality_findings` (exposed via `GET /data-quality`) instead of silently dropped or crashing startup.

---

## 5. Known CSV Data Traps Handled
- **Maintenance trucks:** `T004` (DEL), `T011` (BOM) flagged as `TRUCK_IN_MAINTENANCE`.
- **Off-duty / exhausted drivers:** `D001`, `D002` (`DRIVER_OFF_DUTY`), 6 drivers at `8.5h` (`DRIVER_HOURS_EXHAUSTED`), and `BOM` having `0` on-duty hazmat drivers (`DEPOT_NO_HAZMAT_DRIVER`).
- **Duplicate driver names:** flagged as `INFO` (`DUPLICATE_DRIVER_NAME`) without dropping distinct `driver_id`s.
- **Order traps:** `O0020` / `O0026` (`R2`), `O0027` (`R4`), `O0029` (`R7`), `O0028` (`0 kg` -> quarantined/422), and duplicate `O0001` (`DUPLICATE_ID` -> quarantined).

---

## 6. Assumptions & Next Steps
- **Assumptions:** No authentication (internal dispatcher service); greedy prioritized batch routing instead of global Hungarian/MILP matching; haversine straight-line distances at 40 km/h; drivers/trucks return to home depot on completion. The deadhead term (`10 * depot_to_pickup_km / 100`) is constant per order today because the 4 depots do not overlap within 100 km, and is retained for future overlapping depots. Standard orders use a mild rating weight (`5.0` vs `20.0` for express); in `/orders/route-batch`, `express` orders always route first. Fleet normalizers (`7000.0 kg`, `38.0 m3`) reflect the current `20ft` max truck in `trucks.csv`.
- **Next Steps:** Add `mypy --strict` to CI, derive fleet capacity normalizers dynamically from the loaded fleet, migrate SQLite to PostgreSQL + Alembic for multi-node deployments, and add API key / OAuth middleware.

---

## 7. Verification & Evidence

Verified locally on Python 3.14 (`ruff check .`, `ruff format --check .`, `pytest`, `scripts/validate_data.py`, `scripts/smoke_test.py`, and `scripts/replay_orders.py` against the real `data/*.csv` dataset) and in GitHub Actions across **Python 3.11 and 3.12**:

- **Lint & Format:** `ruff check .` (`All checks passed!`), `ruff format --check .` (`72 files already formatted`).
- **Test Suite & Coverage:** `159 passed`, **96.99%** total branch coverage, **100%** branch coverage on `order_routing/domain/rules.py` (`48` statements, `16` branches, `0` missed).
- **CSV Validation (`scripts/validate_data.py`):** `32` valid trucks, `30` valid drivers, `28` valid orders, `17` findings (`ERROR=2` quarantined `O0028` & duplicate `O0001`, `WARNING=11`, `INFO=4`).
- **Golden Batch (`scripts/replay_orders.py` / `test_golden_batch_db.py`):** `28` valid orders → **`16` routed**, **`12` unroutable**, **`2` quarantined**.
- **Live API Smoke Test (`scripts/smoke_test.py`):**
  - `GET /health` -> `200` (`trucks=32`, `drivers=30`, `status=ok`, `db=ok`)
  - `GET /data-quality` -> `200` (`total=15` fleet findings)
  - `POST /orders/route` -> `201` (`replayed=false`)
  - `POST /orders/route` (replay) -> `200` (`replayed=true`)
  - `POST /orders/route` (overweight `99999.0 kg`) -> `422 ORDER_UNROUTABLE`
  - `DELETE /assignments/SMOKE-001` -> `200 CANCELLED`

### Live `GET /data-quality` Response Screenshot (Real `data/` Fleet)
![GET /data-quality live response](docs/screenshots/data_quality_endpoint.png)
