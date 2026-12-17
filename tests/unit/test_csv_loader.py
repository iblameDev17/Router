"""Unit tests for CSV loading, quarantine, and data-quality reporting."""

from __future__ import annotations

from pathlib import Path

from order_routing.ingest.csv_loader import (
    load_drivers_csv,
    load_fleet_from_dir,
    load_orders_csv,
    load_trucks_csv,
)
from order_routing.ingest.report import DataQualityReport


def _write_csv(path: Path, header: str, rows: list[str]) -> Path:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def test_load_trucks_and_drivers_catches_traps(tmp_path: Path) -> None:
    _write_csv(
        tmp_path / "trucks.csv",
        "truck_id,type,capacity_kg,capacity_m3,gvw_kg,refrigerated,hazmat_approved,depot,status",
        [
            "T004,lcv,1500,8.0,3500,false,false,DEL,maintenance",
            "T011,lcv,1500,8.0,3500,false,false,BOM,maintenance",
            "T016,reefer_hv,5000,28.0,12000,true,true,BOM,available",
            "T016,reefer_hv,5000,28.0,12000,true,true,BOM,available",  # duplicate ID
            "T999,bad,-10,8.0,3500,false,false,DEL,available",  # invalid capacity
            "T998,lcv,1500,8.0,3500,maybe,false,DEL,available",  # invalid bool
        ],
    )
    _write_csv(
        tmp_path / "drivers.csv",
        "driver_id,name,licence_class,hazmat_certified,depot,hours_driven_today,on_duty,rating",
        [
            "D001,Pradeep Kumar,HMV,true,DEL,0.0,false,4.5",
            "D012,Pradeep Kumar,LMV,false,DEL,8.5,true,4.2",
            "D002,Imran Yadav,LMV,false,BOM,0.0,false,4.0",
            "D022,Pradeep Naik,LMV,false,BOM,1.5,true,4.8",
            "D022,Pradeep Naik,LMV,false,BOM,1.5,true,4.8",  # duplicate ID
            "D999,Bad Rating,LMV,false,HYD,0.0,true,5.5",  # rating > 5.0
        ],
    )

    trucks, drivers, findings = load_fleet_from_dir(tmp_path)
    assert [t.truck_id for t in trucks] == ["T004", "T011", "T016"]
    assert [d.driver_id for d in drivers] == ["D001", "D012", "D002", "D022"]

    codes = {f.code for f in findings}
    assert {
        "INVALID_ROW",
        "DUPLICATE_ID",
        "TRUCK_IN_MAINTENANCE",
        "DRIVER_OFF_DUTY",
        "DRIVER_HOURS_EXHAUSTED",
        "DUPLICATE_DRIVER_NAME",
        "DEPOT_NO_HAZMAT_DRIVER",
    } <= codes

    report = DataQualityReport(findings=tuple(findings))
    summary = report.to_dict()
    assert summary["total"] == len(findings)
    assert summary["by_severity"]["ERROR"] == 5


def test_load_orders_catches_zero_weight_and_duplicate_id(tmp_path: Path) -> None:
    orders_csv = _write_csv(
        tmp_path / "orders.csv",
        "order_id,customer,pickup_lat,pickup_lon,drop_lat,drop_lon,weight_kg,volume_m3,temp_controlled,hazmat,priority",
        [
            "O0001,Customer 13,19.076,72.8777,19.2,72.9,500,2.0,false,false,standard",
            "O0028,Customer 02,12.9716,77.5946,13.0,77.6,0,0.0,false,false,standard",
            "O0001,Customer 01,28.6139,77.2090,28.7,77.3,500,2.0,false,false,express",
        ],
    )
    orders, findings = load_orders_csv(orders_csv)
    assert [o.order_id for o in orders] == ["O0001"]
    assert orders[0].customer == "Customer 13"
    assert [(f.code, f.record_id, f.line_no) for f in findings] == [
        ("INVALID_ROW", "O0028", 3),
        ("DUPLICATE_ID", "O0001", 4),
    ]


def test_load_trucks_and_drivers_direct_missing_bool(tmp_path: Path) -> None:
    trucks_csv = _write_csv(
        tmp_path / "trucks.csv",
        "truck_id,type,capacity_kg,capacity_m3,gvw_kg,refrigerated,hazmat_approved,depot,status",
        ["T1,14ft,4000,22,7000,false,false,UNKNOWN,available"],
    )
    drivers_csv = _write_csv(
        tmp_path / "drivers.csv",
        "driver_id,name,licence_class,hazmat_certified,depot,hours_driven_today,on_duty,rating",
        ["D1,Alice,LMV,false,UNKNOWN,0,true,4.5"],
    )

    trucks, truck_findings = load_trucks_csv(trucks_csv)
    drivers, driver_findings = load_drivers_csv(drivers_csv)
    assert trucks == []
    assert drivers == []
    assert truck_findings[0].code == "INVALID_ROW"
    assert driver_findings[0].code == "INVALID_ROW"
