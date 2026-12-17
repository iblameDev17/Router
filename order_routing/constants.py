"""Business constants for the order routing engine."""

EARTH_RADIUS_KM: float = 6371.0
AVERAGE_SPEED_KMPH: float = 40.0
HANDLING_HOURS: float = 0.5
MAX_DRIVER_HOURS_PER_DAY: float = 9.0
MAX_PICKUP_DISTANCE_KM: float = 100.0
HMV_GVW_THRESHOLD_KG: int = 7500
MAX_FLEET_CAPACITY_KG: float = 7000.0
MAX_FLEET_CAPACITY_M3: float = 38.0

DEPOTS: dict[str, tuple[float, float]] = {
    "DEL": (28.6139, 77.2090),
    "BOM": (19.0760, 72.8777),
    "BLR": (12.9716, 77.5946),
    "HYD": (17.3850, 78.4867),
}
