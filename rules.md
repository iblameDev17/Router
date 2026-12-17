# Rules: Order Routing API (Business Truth)

> Read order for every AI agent: `memory.md` -> `rules.md` -> `Architecture.md` -> `design.md` -> `plan.md` (only your Part).
> This file defines every hard routing rule, scoring formula, batch order, data-validation rule, and golden reference outcome. `order_routing/domain/rules.py` must achieve **100% branch coverage** in CI.

## Part I — Constants (`order_routing/constants.py`)

| Constant | Value | Source |
|---|---|---|
| `EARTH_RADIUS_KM` | `6371.0` | `docs/DATA_DICTIONARY.md` |
| `AVERAGE_SPEED_KMPH` | `40.0` | `ASSIGNMENT.md` R7 |
| `HANDLING_HOURS` | `0.5` | `ASSIGNMENT.md` R7 |
| `MAX_DRIVER_HOURS_PER_DAY` | `9.0` | `ASSIGNMENT.md` R7 |
| `MAX_PICKUP_DISTANCE_KM` | `100.0` | `ASSIGNMENT.md` R8 |
| `HMV_GVW_THRESHOLD_KG` | `7500` | `ASSIGNMENT.md` R5 |
| `MAX_FLEET_CAPACITY_KG` | `7000.0` | Largest truck in `trucks.csv` (`20ft`) |
| `MAX_FLEET_CAPACITY_M3` | `38.0` | Largest truck in `trucks.csv` (`20ft`) |
| `DEPOTS` | `DEL: (28.6139, 77.2090)`, `BOM: (19.0760, 72.8777)`, `BLR: (12.9716, 77.5946)`, `HYD: (17.3850, 78.4867)` | `docs/DATA_DICTIONARY.md` |

## Part II — Hard Routing Rules (R1–R8)

Each rule is implemented as a **pure function** in `order_routing/domain/rules.py`. An assignment `(order, truck, driver)` is valid if and only if **all 8 rules pass**.

| Code | Name | Condition to Pass | Notes / Boundary |
|---|---|---|---|
| **R1** | Availability | `truck.status == "available"` AND `driver.on_duty is True` AND `truck.truck_id not in busy_trucks` AND `driver.driver_id not in busy_drivers` | Checked against live DB snapshot of `ACTIVE` assignments |
| **R2** | Capacity | `truck.capacity_kg >= order.weight_kg` AND `truck.capacity_m3 >= order.volume_m3` | Exact equality passes (`<=`) |
| **R3** | Refrigeration | `not order.temp_controlled or truck.refrigerated` | Non-temp orders may still use a reefer if needed (penalised in scoring) |
| **R4** | Hazmat | `not order.hazmat or (truck.hazmat_approved and driver.hazmat_certified)` | Both truck AND driver must qualify |
| **R5** | Licence class | `truck.gvw_kg <= 7500 or driver.licence_class == "HMV"` | Strict `>`: `gvw_kg == 7500` passes with `LMV`; `7501` requires `HMV` |
| **R6** | Same depot | `truck.depot == driver.depot` | Cross-depot truck+driver pairing is forbidden |
| **R7** | Driving hours | `driver.hours_driven_today + estimated_trip_hours <= 9.0` | `estimated_trip_hours = (depot_to_pickup_km + pickup_to_drop_km) / 40.0 + 0.5`; exact `9.0` passes |
| **R8** | Pickup radius | `depot_to_pickup_km <= 100.0` | Straight-line haversine distance from depot to pickup; exact `100.0` passes |

### Trip Estimation Formula
```python
depot_to_pickup_km = haversine_km(depot.lat, depot.lon, order.pickup_lat, order.pickup_lon)
pickup_to_drop_km  = haversine_km(order.pickup_lat, order.pickup_lon, order.drop_lat, order.drop_lon)
estimated_hours    = (depot_to_pickup_km + pickup_to_drop_km) / 40.0 + 0.5
```
Use Earth radius `6371.0 km`.

## Part III — Scoring Rule (Lower Total Score = Better)

When multiple valid `(truck, driver)` pairs exist, `scoring.py` chooses the pair with the **lowest total score**. Every component is explicit, deterministic, and returned inside the API response (`score_breakdown` + human-readable `reason`).

### Truck Cost
```text
utilization   = max(order.weight_kg / truck.capacity_kg, order.volume_m3 / truck.capacity_m3)
truck_cost    = 30.0 * (1.0 - utilization)                                  # tight fit preferred (0..30)
              + 25.0 * (truck.capacity_kg / 7000.0)                         # avoid wasting large trucks on small loads
              + 25.0 * (1 if truck.refrigerated and not order.temp_controlled else 0)
              + 15.0 * (1 if truck.hazmat_approved and not order.hazmat else 0)
              + 10.0 * (depot_to_pickup_km / 100.0)                         # minimize deadhead distance
```

### Driver Cost
```text
rating_weight = 20.0 if order.priority == "express" else 5.0
driver_cost   = rating_weight * (5.0 - driver.rating)                       # express strongly favours top rating
              + 20.0 * (1 if driver.hazmat_certified and not order.hazmat else 0)
              +  8.0 * (1 if driver.licence_class == "HMV" and truck.gvw_kg <= 7500 else 0)
              +  8.0 * (driver.hours_driven_today / 9.0)                    # spread driving load across shift
```

### Total Score & Deterministic Tie-Breaks
```python
sort_key = (
    round(truck_cost + driver_cost, 6),
    round(truck_cost, 6),
    round(driver_cost, 6),
    truck.truck_id,
    driver.driver_id,
)
```
Why this works:
- Right-sizes trucks (both utilization slack and absolute truck size).
- Preserves scarce capabilities (`refrigerated`, `hazmat_approved`, `hazmat_certified`, `HMV`) for orders that truly need them.
- Prioritises higher-rated drivers for `express` orders (4x weight vs `standard`) while balancing daily hours.
- Never uses randomness; identical inputs always pick the exact same pair.

## Part IV — Batch Processing Order (`order_routing/domain/batch_order.py`)

In `POST /orders/route-batch`, earlier orders get first pick of scarce trucks and drivers. Valid orders in the batch are sorted by:
1. **Priority:** `express` before `standard`
2. **Special equipment count (descending):** `temp_controlled + hazmat` (`2` before `1` before `0`)
3. **Payload fraction (descending):** `max(weight_kg / 7000.0, volume_m3 / 38.0)`
4. **Tie-break:** `order_id` ascending

Response items are returned in the **original input order**, alongside a batch summary (`total`, `routed`, `unroutable`, `invalid`, `duplicates_in_batch`, `replayed`).

## Part V — Unroutable Explanation Funnel (`order_routing/domain/explain.py`)

When zero valid pairs exist, return `422 ORDER_UNROUTABLE` with the blocking rule code(s) and plain-English reason(s):
1. Check **R8**: if no depot is within `100 km` of pickup -> blocked by `R8`.
2. Among trucks at in-range depots:
   - If zero trucks fit `(weight_kg, volume_m3)` even ignoring availability -> blocked by `R2`.
   - If zero trucks are available (`status="available"` and not assigned) -> blocked by `R1`.
   - If available trucks exist but none fit `(weight_kg, volume_m3)` -> blocked by `R1`, `R2`.
   - If none are refrigerated (when `temp_controlled=True`) -> blocked by `R3`.
   - If none are hazmat-approved (when `hazmat=True`) -> blocked by `R4`.
3. Among drivers at the surviving trucks' depots:
   - If zero drivers are `on_duty` and unassigned -> blocked by `R1`.
   - If none are `hazmat_certified` (when `hazmat=True`) -> blocked by `R4`.
   - If all surviving trucks have `gvw_kg > 7500` and zero remaining drivers hold `HMV` -> blocked by `R5`.
   - If none can complete the trip within `9.0` hours -> blocked by `R7`.
   - Otherwise -> blocked by `R5`, `R7`.

## Part VI — Input & CSV Validation Rules (Shared Model)

Both `POST /orders/route` and the CSV loader validate through `OrderIn` (Pydantic v2, `extra="forbid"`):
- `order_id`: non-empty string, stripped
- `customer`: non-empty string, stripped
- `pickup_lat`, `drop_lat`: float in `[-90, 90]`, finite
- `pickup_lon`, `drop_lon`: float in `[-180, 180]`, finite
- `weight_kg`: float `> 0`, finite
- `volume_m3`: float `> 0`, finite
- `temp_controlled`: `StrictBool` (CSV loader parses exact `"true"`/`"false"` case-insensitively before constructing)
- `hazmat`: `StrictBool`
- `priority`: `Literal["express", "standard"]`

CSV quarantine policy (never silently drop, never crash startup unless fleet becomes empty):
- **Invalid rows** are quarantined and recorded in `data_quality_findings` with file, line number, record id, severity, code, and message.
- **Duplicate IDs** keep the first occurrence and quarantine subsequent duplicates (`DUPLICATE_ID`).
- **Operational exclusions** (`status="maintenance"`, `on_duty=false`, `hours_driven_today=8.5`, duplicate driver *names*) are loaded as-is (valid data!) and flagged as `INFO`/`WARNING` findings so dispatchers see them in `GET /data-quality`.

## Part VII — Known Traps in Provided CSV Data

Verified directly against `data/trucks.csv`, `data/drivers.csv`, and `data/orders.csv`:
- **`trucks.csv` (32 rows):** 8 trucks per depot; **2 in maintenance**: `T004` (`lcv`, DEL) and `T011` (`lcv`, BOM). Max capacity is `7000 kg` / `38.0 m3`.
- **`drivers.csv` (30 rows):**
  - **2 off-duty:** `D001` (`HMV`, hazmat, DEL) and `D002` (`LMV`, BOM).
  - **6 drivers at `8.5` hours driven today** (cannot fit any trip >= 0.5 h handling + travel): `D007`, `D008`, `D012`, `D017`, `D023`, `D029`.
  - **BOM has 0 on-duty hazmat-certified drivers** (makes any BOM hazmat order unroutable even when a hazmat truck exists).
  - **4 duplicate driver names** (different `driver_id`s — valid, flagged as INFO): `Pradeep Kumar` (`D001`/`D012`), `Imran Yadav` (`D002`/`D021`), `Sunil Singh` (`D009`/`D020`), `Pradeep Naik` (`D022`/`D029`).
- **`orders.csv` (30 rows):**
  - `O0020` (`6100 kg`, `39.7 m3`, DEL): exceeds max truck volume `38.0 m3` -> `UNROUTABLE (R2)`.
  - `O0026` (`9000 kg`, `30.0 m3`, DEL): exceeds max truck weight `7000 kg` -> `UNROUTABLE (R2)`.
  - `O0027` (`500 kg`, `2.0 m3`, `temp+hazmat`, `express`, BOM): BOM has `T016` (`reefer_hv`) but **0 on-duty hazmat drivers** -> `UNROUTABLE (R4)`.
  - `O0028` (`0 kg`, `0.0 m3`, BLR): invalid input -> **quarantined / `422 VALIDATION_ERROR`**.
  - `O0029` (`300 kg`, HYD pickup -> DEL drop, `~1254.4 km`, `~31.88 h`): exceeds 9-hour limit -> `UNROUTABLE (R7)`.
  - Duplicate `O0001` (line 31, Customer 01, DEL): duplicate of line 2 (Customer 13, BOM) -> **quarantined (`DUPLICATE_ID`)**.

## Part VIII — Golden Reference Outcomes (Pinned by Tests)

### Single-order fresh-fleet checks
| Order | Expected Outcome | Pair | Est. Hours | Blocking |
|---|---|---|---|---|
| `O0001` | `ROUTED` | `T015` (reefer, BOM) + `D022` (LMV, r=4.8) | `3.02` | — |
| `O0002` | `ROUTED` | `T013` (14ft, BOM) + `D022` (LMV, r=4.8) | `2.70` | — |
| `O0019` | `ROUTED` | `T006` (20ft, DEL) + `D021` (HMV, r=4.3) | `3.25` | — |
| `O0020` | `UNROUTABLE` | — | — | `R2` |
| `O0021` | `ROUTED` | `T021` (14ft, BLR) + `D003` (HMV, hazmat) | `4.79` | — |
| `O0026` | `UNROUTABLE` | — | — | `R2` |
| `O0027` | `UNROUTABLE` | — | — | `R4` |
| `O0029` | `UNROUTABLE` | — | — | `R7` |

### Full-batch run over valid `orders.csv` (28 valid orders after quarantining `O0028` and duplicate `O0001`)
- **Routed:** `16` orders
- **Unroutable:** `12` orders (`O0027 [R4]`, `O0026 [R2]`, `O0020 [R2]`, `O0016 [R7]`, `O0023 [R7]`, `O0003 [R1, R2]`, `O0013 [R7]`, `O0004 [R7]`, `O0022 [R7]`, `O0015 [R7]`, `O0029 [R7]`, `O0014 [R7]`)
- **Quarantined:** `2` rows (`O0028`, duplicate `O0001`)
