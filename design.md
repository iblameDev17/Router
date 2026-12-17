# Design: API Contract, SQLite Schema & Decisions

> Read order for every AI agent: `memory.md` -> `rules.md` -> `Architecture.md` -> `design.md` -> `plan.md` (only your Part).
> This file is the single source of truth for HTTP endpoints, status codes, error envelopes, idempotency, and SQLite tables.

## 1. Unified Error Envelope

Every `4xx` / `5xx` response uses the same JSON structure (never FastAPI's raw default list, never stack traces):

```json
{
  "error": {
    "code": "ORDER_UNROUTABLE",
    "message": "No valid driver and truck pair satisfied all routing rules.",
    "details": {
      "order_id": "O0026",
      "blocking_rules": ["R2"],
      "reasons": ["No truck in range can carry 9000.0 kg and 30.0 m3 (max fleet: 7000 kg, 38.0 m3)."]
    },
    "request_id": "a1b2c3d4-..."
  }
}
```

| HTTP | `error.code` | When returned |
|---|---|---|
| `400` | `BAD_REQUEST` | Malformed JSON body or batch exceeds `ORDER_ROUTING_MAX_BATCH_SIZE` |
| `404` | `ASSIGNMENT_NOT_FOUND` | `GET`/`DELETE`/`POST complete` on unknown `order_id` |
| `409` | `IDEMPOTENCY_CONFLICT` | Same `order_id` already has an `ACTIVE` assignment with a **different** payload fingerprint |
| `409` | `INVALID_STATE_TRANSITION` | Illegal lifecycle move (e.g. completing a `CANCELLED` assignment or cancelling a `COMPLETED` one) |
| `422` | `VALIDATION_ERROR` | Request body fails Pydantic validation (missing field, weight <= 0, unknown priority, bad coordinates) |
| `422` | `ORDER_UNROUTABLE` | Valid order, but no valid truck+driver pair passes R1–R8 |
| `503` | `SERVICE_BUSY` | SQLite write lock retry budget (3 attempts) exhausted |
| `500` | `INTERNAL_ERROR` | Unexpected bug only (logged with stack trace server-side; generic message to client) |

Every response (success or error) carries the `X-Request-ID` header.

## 2. API Endpoints

| Method & Path | Query / Body | Success | Key Error Codes |
|---|---|---|---|
| `GET /health` | — | `200` `{status, db, trucks, drivers, active_assignments}` | `503` |
| `GET /data-quality` | — | `200` findings summary + list from `data_quality_findings` | — |
| `GET /drivers` | `?available_only=false&depot=DEL` | `200` list of drivers with `assigned_order_id` and `is_available` | `422` |
| `GET /trucks` | `?available_only=false&depot=DEL` | `200` list of trucks with `assigned_order_id` and `is_available` | `422` |
| `POST /orders/route` | `OrderIn` JSON | `201` (new) / `200` (idempotent replay) | `400`, `409`, `422`, `503` |
| `POST /orders/route-batch` | `{ "orders": [OrderIn, ...] }` | `200` `{summary, results}` (results in input order) | `400`, `422` |
| `GET /assignments` | `?status=ACTIVE` | `200` list of assignments | `422` |
| `GET /assignments/{order_id}` | — | `200` latest assignment for `order_id` | `404` |
| `DELETE /assignments/{order_id}` | — | `200` cancelled assignment (idempotent if already `CANCELLED`) | `404`, `409` |
| `POST /assignments/{order_id}/complete` | — | `200` completed assignment + updated driver hours (idempotent if already `COMPLETED`) | `404`, `409` |

### Routing Success Payload (`POST /orders/route` -> `201` or `200`)
```json
{
  "order_id": "O0002",
  "status": "ACTIVE",
  "replayed": false,
  "depot": "BOM",
  "truck": { "truck_id": "T013", "type": "14ft", "capacity_kg": 4000, "capacity_m3": 22.0, "gvw_kg": 7000, "refrigerated": false, "hazmat_approved": true },
  "driver": { "driver_id": "D022", "name": "Pradeep Naik", "licence_class": "LMV", "hazmat_certified": false, "rating": 4.8, "hours_driven_today": 1.5 },
  "depot_to_pickup_km": 15.26,
  "pickup_to_drop_km": 72.62,
  "total_distance_km": 87.88,
  "estimated_hours": 2.7,
  "score": 39.38,
  "score_breakdown": { "truck_cost": 34.05, "driver_cost": 5.33 },
  "valid_pairs_considered": 11,
  "reason": "Selected T013 (14ft, BOM) + D022 (LMV, rating 4.8) as the lowest-cost pair out of 11 valid options..."
}
```

## 3. SQLite Schema (`order_routing/db/schema.py`)

WAL mode, `foreign_keys = ON`, `busy_timeout = ORDER_ROUTING_BUSY_TIMEOUT_MS`.

```sql
CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trucks (
    truck_id        TEXT PRIMARY KEY,
    type            TEXT NOT NULL,
    capacity_kg     REAL NOT NULL CHECK (capacity_kg > 0),
    capacity_m3     REAL NOT NULL CHECK (capacity_m3 > 0),
    gvw_kg          INTEGER NOT NULL CHECK (gvw_kg > 0),
    refrigerated    INTEGER NOT NULL CHECK (refrigerated IN (0, 1)),
    hazmat_approved INTEGER NOT NULL CHECK (hazmat_approved IN (0, 1)),
    depot           TEXT NOT NULL CHECK (depot IN ('DEL', 'BOM', 'BLR', 'HYD')),
    status          TEXT NOT NULL CHECK (status IN ('available', 'maintenance'))
);

CREATE TABLE IF NOT EXISTS drivers (
    driver_id          TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    licence_class      TEXT NOT NULL CHECK (licence_class IN ('LMV', 'HMV')),
    hazmat_certified   INTEGER NOT NULL CHECK (hazmat_certified IN (0, 1)),
    depot              TEXT NOT NULL CHECK (depot IN ('DEL', 'BOM', 'BLR', 'HYD')),
    hours_driven_today REAL NOT NULL CHECK (hours_driven_today >= 0),
    on_duty            INTEGER NOT NULL CHECK (on_duty IN (0, 1)),
    rating             REAL NOT NULL CHECK (rating BETWEEN 1.0 AND 5.0)
);

CREATE TABLE IF NOT EXISTS assignments (
    assignment_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id           TEXT NOT NULL,
    customer           TEXT NOT NULL,
    payload_hash       TEXT NOT NULL,
    order_json         TEXT NOT NULL,
    depot              TEXT NOT NULL,
    truck_id           TEXT NOT NULL REFERENCES trucks(truck_id),
    driver_id          TEXT NOT NULL REFERENCES drivers(driver_id),
    status             TEXT NOT NULL CHECK (status IN ('ACTIVE', 'CANCELLED', 'COMPLETED')),
    depot_to_pickup_km REAL NOT NULL,
    pickup_to_drop_km  REAL NOT NULL,
    estimated_hours    REAL NOT NULL,
    score              REAL NOT NULL,
    score_breakdown    TEXT NOT NULL,
    reason             TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

-- DB-level concurrency guards: double-booking is physically impossible
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_order  ON assignments(order_id)  WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_truck  ON assignments(truck_id)  WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_driver ON assignments(driver_id) WHERE status = 'ACTIVE';

CREATE TABLE IF NOT EXISTS routing_events (
    event_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_quality_findings (
    finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL,
    line_no    INTEGER,
    record_id  TEXT,
    severity   TEXT NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'ERROR')),
    code       TEXT NOT NULL,
    message    TEXT NOT NULL
);
```

## 4. Idempotency Fingerprint
`payload_hash = sha256(json.dumps(canonical_order_dict, sort_keys=True, separators=(",", ":")))`
- If an `ACTIVE` assignment exists for `order_id`:
  - Same `payload_hash` -> return `200` with `replayed: true` (no new DB row).
  - Different `payload_hash` -> return `409 IDEMPOTENCY_CONFLICT`.
- If the previous assignment for `order_id` was `CANCELLED`, allow re-routing cleanly (creates a new `ACTIVE` row).
- If `COMPLETED`, return `409 INVALID_STATE_TRANSITION` (an already-delivered order cannot be dispatched again).

## 5. Lifecycle State Machine

```text
  (none) --[POST /orders/route]--> ACTIVE
  ACTIVE --[DELETE /assignments/{id}]--> CANCELLED  (frees truck & driver; hours unchanged)
  ACTIVE --[POST /assignments/{id}/complete]--> COMPLETED (frees truck & driver; driver.hours_driven_today += estimated_hours)
  CANCELLED --[DELETE]--> CANCELLED (200 idempotent)
  COMPLETED --[POST /complete]--> COMPLETED (200 idempotent)
  CANCELLED --[POST /complete]--> 409 INVALID_STATE_TRANSITION
  COMPLETED --[DELETE]--> 409 INVALID_STATE_TRANSITION
```

## 6. Key Design Decisions (Interview Cheat-Sheet)
1. **Why SQLite + WAL + `BEGIN IMMEDIATE` + partial unique indexes?** Zero-ops persistence across restarts, real write locking, and database-enforced invariants preventing double-booking even across worker processes.
2. **Why no ORM?** Only 5 small tables; plain SQL makes locking, transactions, and partial unique indexes explicit and auditable.
3. **Why `422` for unroutable orders instead of `500` or `200`?** Unroutable is a business/domain outcome, not a server crash, and not a successful assignment. The body clearly lists `blocking_rules` and human-readable reasons.
4. **Why batch routes per-order in one lock hold?** Earlier orders get scarce resources in a documented order (`express`, special equipment, payload size), bad rows never fail the whole batch, and other threads cannot sneak in mid-batch.
5. **Why shared `OrderIn` Pydantic model for API and CSV?** One validation truth means CSV traps and bad API calls fail the exact same way.
