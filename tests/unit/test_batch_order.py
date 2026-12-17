"""Unit tests for deterministic batch processing order."""

from __future__ import annotations

from order_routing.domain.batch_order import sort_orders_for_batch
from tests.factories import make_order


def test_batch_sort_order_matches_specification() -> None:
    o_std_small = make_order("O0001", priority="standard", weight_kg=500.0, volume_m3=2.0)
    o_std_large = make_order("O0002", priority="standard", weight_kg=6000.0, volume_m3=10.0)
    o_std_spec = make_order(
        "O0003", priority="standard", temp_controlled=True, weight_kg=100.0, volume_m3=1.0
    )
    o_exp_plain_b = make_order("O0005", priority="express", weight_kg=1000.0, volume_m3=5.0)
    o_exp_plain_a = make_order("O0004", priority="express", weight_kg=1000.0, volume_m3=5.0)
    o_exp_both = make_order(
        "O0006", priority="express", temp_controlled=True, hazmat=True, weight_kg=500.0
    )

    ordered = sort_orders_for_batch(
        [o_std_small, o_std_large, o_std_spec, o_exp_plain_b, o_exp_plain_a, o_exp_both]
    )
    assert [o.order_id for o in ordered] == [
        "O0006",  # express + 2 special flags
        "O0004",  # express + 0 flags, tie-break order_id asc
        "O0005",  # express + 0 flags
        "O0003",  # standard + 1 special flag
        "O0002",  # standard + 0 flags, larger payload fraction
        "O0001",  # standard + 0 flags, smaller payload fraction
    ]
