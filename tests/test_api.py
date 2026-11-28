"""Brick Owl API client tests (repo-specific)."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.brickowl.api import (
    BrickOwlClient,
    MarketplaceAuthError,
    MarketplaceConnectionError,
    MarketplaceError,
    MarketplaceNotSupportedError,
    MarketplaceRateLimitError,
    client as client_mod,
)

FIXTURES = Path(__file__).parent / "fixtures"
BASE = client_mod.BASE_URL


def _load(name: str):
    return json.loads((FIXTURES / name).read_text())


def _client(hass: HomeAssistant) -> BrickOwlClient:
    return BrickOwlClient(async_get_clientsession(hass), api_key="test-key")


async def test_store_orders_one_call_per_status(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        re.compile(f"{BASE}/order/list.*status=2.*|{BASE}/order/list.*key=.*status=2"),
        json=_load("order_list_payment_received.json"),
    )
    aioclient_mock.get(re.compile(f"{BASE}/order/list.*"), json=[])
    orders = await _client(hass).async_get_store_orders(
        ["Payment Received", "Processing", "Not A Status"]
    )

    assert aioclient_mock.call_count == 2  # unknown status skipped
    queries = [call[1].query for call in aioclient_mock.mock_calls]
    assert [q["status"] for q in queries] == ["2", "3"]
    assert all(q["key"] == "test-key" for q in queries)
    assert all("list_type" not in q for q in queries)

    first, second = orders
    assert first.order_id == "7000001"
    assert first.status == "Payment Received"
    assert (first.lots, first.pieces) == (3, 12)
    assert first.subtotal == Decimal("10.50")
    assert first.currency == "USD"
    assert first.date_ordered is not None and first.date_ordered.tzinfo is not None
    assert not hasattr(first, "buyer_name")
    # Falls back to status_id, epoch time and base_order_total.
    assert second.status == "Payment Received"
    assert second.date_ordered is not None and second.date_ordered.year == 2025
    assert second.subtotal == Decimal("4.25")


async def test_inbound_orders_use_customer_list(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(re.compile(f"{BASE}/order/list.*"), json=[])
    await _client(hass).async_get_inbound_orders(["Processing"])
    assert aioclient_mock.mock_calls[0][1].query["list_type"] == "customer"


async def test_inventory(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        re.compile(f"{BASE}/inventory/list.*"), json=_load("inventory_list.json")
    )
    lots = await _client(hass).async_get_inventory()
    assert [lot.quantity for lot in lots] == [100, 7, 2]
    assert lots[0].unit_cost == Decimal("0.010")
    assert lots[0].condition == "new" and lots[0].listed
    assert lots[1].condition == "used" and not lots[1].listed
    assert lots[1].unit_cost is None
    assert lots[2].condition == "new" and lots[2].listed


async def test_inventory_falls_back_to_lot_list(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(re.compile(f"{BASE}/inventory/list.*"), status=404)
    aioclient_mock.get(
        re.compile(f"{BASE}/lot/list.*"), json=_load("inventory_list.json")
    )
    assert len(await _client(hass).async_get_inventory()) == 3


async def test_inventory_neither_endpoint(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(re.compile(f"{BASE}/.*"), status=404)
    with pytest.raises(MarketplaceNotSupportedError):
        await _client(hass).async_get_inventory()


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, None, MarketplaceAuthError),
        (403, None, MarketplaceAuthError),
        (429, None, MarketplaceRateLimitError),
        (404, None, MarketplaceNotSupportedError),
        (502, None, MarketplaceConnectionError),
        (200, {"error": "Invalid Key"}, MarketplaceAuthError),
        (200, {"error": "Something else"}, MarketplaceError),
    ],
)
async def test_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status, body, error
) -> None:
    aioclient_mock.get(re.compile(f"{BASE}/.*"), status=status, json=body)
    with pytest.raises(error):
        await _client(hass).async_validate()


async def test_connection_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(re.compile(f"{BASE}/.*"), exc=TimeoutError())
    with pytest.raises(MarketplaceConnectionError):
        await _client(hass).async_get_store_orders(["Processing"])
