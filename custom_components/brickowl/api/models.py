"""Marketplace-neutral data models.

This module must stay identical in ha-bricklink and ha-brickowl so the two
API clients can be merged later. It has no Home Assistant imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Order:
    """One order header, normalized from either marketplace.

    Buyer and shipping details are deliberately not carried here, so they
    never reach Home Assistant state or the recorder.
    """

    order_id: str
    status: str
    date_ordered: datetime | None
    date_status_changed: datetime | None
    lots: int | None
    pieces: int | None
    subtotal: Decimal | None
    grand_total: Decimal | None
    currency: str | None


@dataclass(frozen=True, slots=True)
class Lot:
    """One inventory lot, normalized from either marketplace."""

    lot_id: str
    quantity: int
    unit_price: Decimal | None
    unit_cost: Decimal | None
    condition: str | None  # "new", "used" or None when unknown
    listed: bool  # False for stockroom (BrickLink) or not-for-sale (Brick Owl)
