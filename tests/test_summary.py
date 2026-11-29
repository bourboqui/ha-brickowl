"""Tests for the HA-free summary module. Identical in both repos."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
import importlib

from .common import PKG, Lot
from .conftest import (
    INBOUND_ORDERS,
    LOTS,
    OPEN_ONLY,
    PICK,
    SHIP,
    STORE_ORDERS,
    make_order,
)

summary = importlib.import_module(f"{PKG}.api.summary")


def _summarize(store=STORE_ORDERS, inbound=INBOUND_ORDERS):
    return summary.summarize_orders(
        store,
        inbound,
        open_statuses=[PICK, SHIP, OPEN_ONLY],
        to_pick_statuses=[PICK],
        to_ship_statuses=[SHIP],
        inbound_statuses=[o.status for o in INBOUND_ORDERS],
    )


def test_order_groups() -> None:
    s = _summarize()
    assert (s.open.count, s.open.lots, s.open.pieces) == (4, 11, 66)
    assert s.open.value == Decimal("45.75")
    assert s.open.currency == "USD"
    assert (s.to_pick.count, s.to_pick.lots, s.to_pick.pieces) == (2, 4, 14)
    assert (s.to_ship.count, s.to_ship.pieces) == (1, 50)
    assert s.to_pick.oldest.day == 20
    assert s.open.newest.day == 25
    assert s.open.newest_order_id == "1004"
    assert s.by_status == {PICK: 2, SHIP: 1, OPEN_ONLY: 1}
    assert s.inbound is not None and s.inbound.count == 1


def test_inbound_failure_is_none() -> None:
    assert _summarize(inbound=None).inbound is None


def test_empty_group_is_zero() -> None:
    s = _summarize(store=[])
    for group in (s.open, s.to_pick, s.to_ship):
        assert (group.count, group.lots, group.pieces) == (0, 0, 0)
        assert group.value == Decimal(0)
        assert group.currency is None
        # No order means no date: timestamps stay unknown.
        assert group.oldest is None and group.newest is None


def test_unreported_numbers_stay_unknown() -> None:
    blank = replace(
        make_order("9", PICK, 1, 1, 1, "3.00"), lots=None, pieces=None, subtotal=None
    )
    s = _summarize(store=[blank])
    assert s.to_pick.count == 1
    assert (s.to_pick.lots, s.to_pick.pieces, s.to_pick.value) == (None, None, None)


def test_value_without_currency() -> None:
    """Brick Owl's order list has amounts but no currency."""
    orders = [replace(o, currency=None) for o in STORE_ORDERS]
    s = _summarize(store=orders)
    assert s.open.value == Decimal("45.75")
    assert s.open.currency is None
    assert s.open.value_by_currency == {}


def test_value_with_and_without_currency_is_unknown() -> None:
    orders = [
        *STORE_ORDERS,
        replace(make_order("9", PICK, 1, 1, 1, "3"), currency=None),
    ]
    assert _summarize(store=orders).to_pick.value is None


def test_mixed_currency_has_no_single_value() -> None:
    eur = replace(make_order("9", PICK, 1, 1, 1, "3.00"), currency="EUR")
    s = _summarize(store=[*STORE_ORDERS, eur])
    assert s.to_pick.value is None
    assert s.to_pick.value_by_currency == {
        "USD": Decimal("14.50"),
        "EUR": Decimal("3.00"),
    }


def test_order_list_is_capped_and_newest_first() -> None:
    orders = [make_order(str(i), PICK, 1 + i % 28, 1, 1, "1") for i in range(80)]
    listed = _summarize(store=orders).to_pick.order_list()
    assert len(listed) == summary.MAX_LISTED_ORDERS
    assert listed[0]["date_ordered"] >= listed[-1]["date_ordered"]
    assert set(listed[0]) == {
        "order_id",
        "status",
        "date_ordered",
        "lots",
        "pieces",
        "subtotal",
        "currency",
    }


def test_inventory() -> None:
    s = summary.summarize_inventory(LOTS)
    assert (s.lots, s.pieces) == (3, 115)
    assert s.value == Decimal("30.00")
    assert s.cost == Decimal("4.50")
    assert s.lots_with_cost == 2
    assert (s.new_pieces, s.used_pieces) == (105, 10)
    assert (s.unlisted_lots, s.unlisted_pieces) == (1, 5)


def test_inventory_without_cost() -> None:
    s = summary.summarize_inventory([Lot("1", 3, Decimal("1"), None, None, True)])
    assert s.cost is None
    assert s.value == Decimal("3")
