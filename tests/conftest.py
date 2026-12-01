"""Shared fixtures. Identical in ha-bricklink and ha-brickowl.

All order and lot data here is invented; it contains no real buyer details.
"""

from __future__ import annotations

from collections.abc import Generator, Iterable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .common import PKG, C, Lot, Order

CREDENTIALS = {key: f"test-{key}" for key in (*C.IDENTITY_FIELDS, *C.CREDENTIAL_FIELDS)}
# Documentation-only address (RFC 5737), used in place of a real lookup.
TEST_PUBLIC_IP = "203.0.113.7"


@pytest.fixture(autouse=True)
def public_ip_lookup() -> Generator[Any]:
    """Never look up the real public IP in tests."""
    with patch(
        f"{PKG}.config_flow._async_public_ip", return_value=TEST_PUBLIC_IP
    ) as lookup:
        yield lookup


def _status_only_open() -> str:
    """An open status that is neither 'to pick' nor 'to ship'."""
    return next(
        s
        for s in C.DEFAULT_OPEN_STATUSES
        if s not in C.DEFAULT_TO_PICK_STATUSES and s not in C.DEFAULT_TO_SHIP_STATUSES
    )


PICK = C.DEFAULT_TO_PICK_STATUSES[0]
SHIP = C.DEFAULT_TO_SHIP_STATUSES[0]
OPEN_ONLY = _status_only_open()
INBOUND = C.DEFAULT_INBOUND_STATUSES[0]


def make_order(
    order_id: str, status: str, day: int, lots: int, pieces: int, subtotal: str
) -> Order:
    when = datetime(2026, 11, day, 12, 0, tzinfo=UTC)
    return Order(
        order_id=order_id,
        status=status,
        date_ordered=when,
        date_status_changed=when,
        lots=lots,
        pieces=pieces,
        subtotal=Decimal(subtotal),
        grand_total=Decimal(subtotal) + 5,
        currency="USD",
    )


STORE_ORDERS = [
    make_order("1001", PICK, 20, 3, 10, "12.50"),
    make_order("1002", PICK, 22, 1, 4, "2.00"),
    make_order("1003", SHIP, 18, 5, 50, "30.00"),
    make_order("1004", OPEN_ONLY, 25, 2, 2, "1.25"),
]
INBOUND_ORDERS = [make_order("2001", INBOUND, 19, 7, 70, "40.00")]
LOTS = [
    Lot("1", 100, Decimal("0.10"), Decimal("0.02"), "new", True),
    Lot("2", 10, Decimal("1.00"), None, "used", True),
    Lot("3", 5, Decimal("2.00"), Decimal("0.50"), "new", False),
]


class FakeClient:
    """Stands in for the marketplace API client."""

    def __init__(self) -> None:
        self.store_orders: list[Order] = list(STORE_ORDERS)
        self.inbound_orders: list[Order] = list(INBOUND_ORDERS)
        self.lots: list[Lot] = list(LOTS)
        self.store_error: Exception | None = None
        self.inbound_error: Exception | None = None
        self.inventory_error: Exception | None = None
        self.validate_error: Exception | None = None
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    async def async_get_store_orders(self, statuses: Iterable[str]) -> list[Order]:
        wanted = tuple(statuses)
        self.calls.append(("store", wanted))
        if self.store_error:
            raise self.store_error
        return [o for o in self.store_orders if o.status in wanted]

    async def async_get_inbound_orders(self, statuses: Iterable[str]) -> list[Order]:
        wanted = tuple(statuses)
        self.calls.append(("inbound", wanted))
        if self.inbound_error:
            raise self.inbound_error
        return [o for o in self.inbound_orders if o.status in wanted]

    async def async_get_inventory(self) -> list[Lot]:
        self.calls.append(("inventory", ()))
        if self.inventory_error:
            raise self.inventory_error
        return list(self.lots)

    async def async_validate(self) -> None:
        if self.validate_error:
            raise self.validate_error


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Let Home Assistant load the integration under test."""


@pytest.fixture
def fake_client() -> Generator[FakeClient]:
    """Patch the client factory everywhere it is used."""
    client = FakeClient()
    with (
        patch(f"{PKG}.create_client", return_value=client),
        patch(f"{PKG}.config_flow.create_client", return_value=client),
    ):
        yield client


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry with test credentials."""
    return MockConfigEntry(
        domain=C.DOMAIN,
        title=f"{C.MARKETPLACE_NAME} store",
        unique_id="test-account",
        data=CREDENTIALS,
        minor_version=2,
    )


@pytest.fixture
def entity_registry_enabled_by_default() -> Generator[None]:
    """Create entities enabled even if they are disabled by default."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        new_callable=PropertyMock,
        return_value=True,
    ):
        yield
