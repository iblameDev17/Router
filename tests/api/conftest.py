"""Shared fixtures for API tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from order_routing.config import Settings
from order_routing.main import create_app


def write_sample_fleet_csvs(data_dir: Path) -> None:
    """Write a realistic multi-depot fleet CSV pair including known traps."""
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "trucks.csv").write_text(
        "\n".join(
            [
                "truck_id,type,capacity_kg,capacity_m3,gvw_kg,refrigerated,hazmat_approved,depot,status",
                "T004,lcv,1500,8.0,3500,false,false,DEL,maintenance",
                "T006,20ft,7000,38.0,16000,false,false,DEL,available",
                "T013,14ft,4000,22.0,7000,false,true,BOM,available",
                "T015,reefer,4000,20.0,7500,true,false,BOM,available",
                "T021,14ft,4000,22.0,7000,false,true,BLR,available",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (data_dir / "drivers.csv").write_text(
        "\n".join(
            [
                "driver_id,name,licence_class,hazmat_certified,depot,hours_driven_today,on_duty,rating",
                "D001,Pradeep Kumar,HMV,true,DEL,0.0,false,4.5",
                "D021,Imran Yadav,HMV,false,DEL,1.0,true,4.3",
                "D022,Pradeep Naik,LMV,false,BOM,1.5,true,4.8",
                "D003,Ramesh Nair,HMV,true,BLR,0.5,true,4.7",
                "D012,Pradeep Kumar,LMV,false,DEL,8.5,true,4.1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


@pytest.fixture
def api_client(tmp_path: Path) -> Iterator[TestClient]:
    """Return a TestClient backed by an isolated temp SQLite DB and CSVs."""
    data_dir = tmp_path / "data"
    write_sample_fleet_csvs(data_dir)
    settings = Settings(
        db_path=tmp_path / "routing.db",
        data_dir=data_dir,
        max_batch_size=10,
    )
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
