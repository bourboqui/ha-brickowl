"""Brick Owl API client tests (repo-specific)."""

from __future__ import annotations

from decimal import Decimal
import importlib
import json
from pathlib import Path
import re
from unittest.mock import MagicMock, patch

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
    return BrickOwlClient(
        async_get_clientsession(hass), api_key="test-key", user_agent="My Key"
    )


async def test_store_orders_one_unfiltered_call(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        re.compile(f"{BASE}/order/list.*"), json=_load("order_list.json")
    )
    orders = await _client(hass).async_get_store_orders(
        ["Payment Received", "Processing", "Not A Status"]
    )

    assert aioclient_mock.call_count == 1
    query = aioclient_mock.mock_calls[0][1].query
    assert query["key"] == "test-key"
    assert "status" not in query and "list_type" not in query
    assert query["limit"] == "5000"
    # Brick Owl requires the User-Agent to be the key's name.
    assert aioclient_mock.mock_calls[0][3]["User-Agent"] == "My Key"

    first, second = orders
    assert first.order_id == "7000001"
    assert first.status == "Payment Received"
    assert (first.lots, first.pieces) == (3, 12)
    assert first.grand_total == Decimal("15.50")
    assert first.currency is None  # not in the list; HA's currency is used
    assert not hasattr(first, "buyer_name")
    # order_date as epoch seconds and as "YYYY-MM-DD HH:MM:SS".
    assert first.date_ordered is not None and first.date_ordered.tzinfo is not None
    assert second.status == "Processing"
    assert second.date_ordered is not None
    assert (second.date_ordered.day, second.date_ordered.hour) == (21, 9)
    assert second.date_ordered.tzinfo is not None


async def test_no_statuses_makes_no_call(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    assert await _client(hass).async_get_store_orders([]) == []
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-01T12:00:00+00:00", (2026, 11, 1, 12)),
        ("2026-11-01 12:00:00", (2026, 11, 1, 12)),
        ("1795898631", (2026, 11, 28, 20)),
        ("not a date", None),
        ("", None),
    ],
)
def test_datetime_formats(value: str, expected) -> None:
    parsed = client_mod._datetime(value)
    if expected is None:
        assert parsed is None
    else:
        assert parsed is not None and parsed.tzinfo is not None
        assert (parsed.year, parsed.month, parsed.day, parsed.hour) == expected


async def test_inbound_orders_use_customer_list(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(re.compile(f"{BASE}/order/list.*"), json=[])
    assert await _client(hass).async_get_inbound_orders(["Processing"]) == []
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
    # Sale price, not the pre-sale base price.
    assert lots[2].unit_price == Decimal("0.85")
    # Unlisted lots are only returned with active_only=0.
    assert aioclient_mock.mock_calls[0][1].query["active_only"] == "0"


async def test_inventory_not_supported(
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


def test_user_agent_version_matches_manifest() -> None:
    manifest = json.loads(
        (
            Path(__file__).parents[1] / "custom_components/brickowl/manifest.json"
        ).read_text()
    )
    assert manifest["version"] == client_mod.VERSION
    assert client_mod.USER_AGENT.startswith(f"ha-brickowl/{manifest['version']} ")


def test_client_sends_key_name_as_user_agent() -> None:
    marketplace = importlib.import_module("custom_components.brickowl.marketplace")
    with patch.object(marketplace, "BrickOwlClient") as client_cls:
        marketplace.create_client(MagicMock(), {"api_key": "k", "key_name": "Shop"})
    assert client_cls.call_args.kwargs["user_agent"] == "Shop"


async def test_order_list_at_cap_warns(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(client_mod, "ORDER_LIST_LIMIT", 2)
    aioclient_mock.get(
        re.compile(f"{BASE}/order/list.*"), json=_load("order_list.json")[:2]
    )
    await _client(hass).async_get_store_orders(["Processing"])
    assert "maximum of 2 orders" in caplog.text
