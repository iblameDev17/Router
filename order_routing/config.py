"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _parse_bool(raw: str | None, *, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Immutable application configuration."""

    db_path: Path = Path("var/routing.db")
    data_dir: Path = Path("data")
    reseed: bool = False
    max_batch_size: int = 100
    busy_timeout_ms: int = 5000
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from ORDER_ROUTING_* environment variables."""
        return cls(
            db_path=Path(os.getenv("ORDER_ROUTING_DB_PATH", "var/routing.db")),
            data_dir=Path(os.getenv("ORDER_ROUTING_DATA_DIR", "data")),
            reseed=_parse_bool(os.getenv("ORDER_ROUTING_RESEED"), default=False),
            max_batch_size=int(os.getenv("ORDER_ROUTING_MAX_BATCH_SIZE", "100")),
            busy_timeout_ms=int(os.getenv("ORDER_ROUTING_BUSY_TIMEOUT_MS", "5000")),
            log_level=os.getenv("ORDER_ROUTING_LOG_LEVEL", "INFO").strip().upper(),
        )
