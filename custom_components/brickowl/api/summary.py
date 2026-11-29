"""Turn normalized orders and lots into the numbers the sensors show.

This module must stay identical in ha-bricklink and ha-brickowl. It has no
Home Assistant imports.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from .models import Lot, Order

# Cap on the per-order list exposed as an attribute. The recorder refuses
# attributes over 16 KiB, so this keeps the open-orders sensor recordable.
MAX_LISTED_ORDERS = 50


def _sum_optional(values: Iterable[int | None]) -> int | None:
    """Sum the known values.

    No orders at all is a real zero. None only when there are orders but
    none of them reports the number.
    """
    values = list(values)
    known = [v for v in values if v is not None]
    if not values:
        return 0
    return sum(known) if known else None


@dataclass(frozen=True, slots=True)
class OrderGroup:
    """Totals for a set of orders.

    ``currency`` is None when the orders do not say which currency they are
    in (Brick Owl's order list does not); the sensors then show the store's
    or Home Assistant's currency.
    """

    count: int
    lots: int | None
    pieces: int | None
    value: Decimal | None
    currency: str | None
    value_by_currency: dict[str, Decimal]
    oldest: datetime | None
    newest: datetime | None
    newest_order_id: str | None
    orders: tuple[Order, ...]

    @classmethod
    def from_orders(cls, orders: Sequence[Order]) -> OrderGroup:
        """Build totals from a list of orders."""
        # Orders that do not name a currency are totalled under None.
        totals: dict[str | None, Decimal] = {}
        for order in orders:
            if order.subtotal is None:
                continue
            totals[order.currency] = (
                totals.get(order.currency, Decimal(0)) + order.subtotal
            )
        by_currency = {k: v for k, v in totals.items() if k is not None}
        # A single-number value only makes sense in one currency. No orders
        # is a value of zero; orders without any amount leave it unknown.
        value: Decimal | None = None
        currency: str | None = None
        if not orders:
            value = Decimal(0)
        elif len(totals) == 1:
            currency, value = next(iter(totals.items()))
        dated = sorted(
            ((o.date_ordered, o) for o in orders if o.date_ordered is not None),
            key=lambda pair: pair[0],
        )
        oldest = dated[0][1] if dated else None
        newest = dated[-1][1] if dated else None
        return cls(
            count=len(orders),
            lots=_sum_optional(o.lots for o in orders),
            pieces=_sum_optional(o.pieces for o in orders),
            value=value,
            currency=currency,
            value_by_currency=by_currency,
            oldest=oldest.date_ordered if oldest else None,
            newest=newest.date_ordered if newest else None,
            newest_order_id=newest.order_id if newest else None,
            orders=tuple(orders),
        )

    def order_list(self) -> list[dict[str, object]]:
        """Return a compact, recorder-safe list of the orders, newest first."""
        ordered = sorted(
            self.orders,
            key=lambda o: o.date_ordered.timestamp() if o.date_ordered else 0.0,
            reverse=True,
        )
        return [
            {
                "order_id": o.order_id,
                "status": o.status,
                "date_ordered": o.date_ordered.isoformat() if o.date_ordered else None,
                "lots": o.lots,
                "pieces": o.pieces,
                "subtotal": float(o.subtotal) if o.subtotal is not None else None,
                "currency": o.currency,
            }
            for o in ordered[:MAX_LISTED_ORDERS]
        ]


@dataclass(frozen=True, slots=True)
class OrdersSummary:
    """Everything the order sensors need from one refresh."""

    open: OrderGroup
    to_pick: OrderGroup
    to_ship: OrderGroup
    by_status: dict[str, int]
    inbound: OrderGroup | None  # None when the inbound fetch failed
    inbound_by_status: dict[str, int] = field(default_factory=dict)


def summarize_orders(
    store_orders: Sequence[Order],
    inbound_orders: Sequence[Order] | None,
    *,
    open_statuses: Iterable[str],
    to_pick_statuses: Iterable[str],
    to_ship_statuses: Iterable[str],
    inbound_statuses: Iterable[str],
) -> OrdersSummary:
    """Group store orders by the user's status mapping."""
    open_set = set(open_statuses)
    pick_set = set(to_pick_statuses)
    ship_set = set(to_ship_statuses)
    inbound_set = set(inbound_statuses)

    inbound_group: OrderGroup | None = None
    inbound_counts: dict[str, int] = {}
    if inbound_orders is not None:
        inbound_group = OrderGroup.from_orders(
            [o for o in inbound_orders if o.status in inbound_set]
        )
        inbound_counts = dict(Counter(o.status for o in inbound_orders))

    return OrdersSummary(
        open=OrderGroup.from_orders([o for o in store_orders if o.status in open_set]),
        to_pick=OrderGroup.from_orders(
            [o for o in store_orders if o.status in pick_set]
        ),
        to_ship=OrderGroup.from_orders(
            [o for o in store_orders if o.status in ship_set]
        ),
        by_status=dict(Counter(o.status for o in store_orders)),
        inbound=inbound_group,
        inbound_by_status=inbound_counts,
    )


@dataclass(frozen=True, slots=True)
class InventorySummary:
    """Everything the inventory sensors need from one refresh."""

    lots: int
    pieces: int
    value: Decimal
    cost: Decimal | None  # None when the marketplace exposes no cost basis
    lots_with_cost: int
    new_pieces: int
    used_pieces: int
    unlisted_lots: int
    unlisted_pieces: int


def summarize_inventory(lots: Sequence[Lot]) -> InventorySummary:
    """Add up quantity, listed value and cost basis across all lots."""
    value = Decimal(0)
    cost = Decimal(0)
    lots_with_cost = 0
    for lot in lots:
        if lot.unit_price is not None:
            value += lot.unit_price * lot.quantity
        if lot.unit_cost is not None:
            cost += lot.unit_cost * lot.quantity
            lots_with_cost += 1
    return InventorySummary(
        lots=len(lots),
        pieces=sum(lot.quantity for lot in lots),
        value=value,
        cost=cost if lots_with_cost else None,
        lots_with_cost=lots_with_cost,
        new_pieces=sum(lot.quantity for lot in lots if lot.condition == "new"),
        used_pieces=sum(lot.quantity for lot in lots if lot.condition == "used"),
        unlisted_lots=sum(1 for lot in lots if not lot.listed),
        unlisted_pieces=sum(lot.quantity for lot in lots if not lot.listed),
    )
