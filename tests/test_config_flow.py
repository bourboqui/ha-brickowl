"""Config and options flow tests. Identical in both repos."""

from __future__ import annotations

import importlib

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
import pytest

from .common import PKG, C
from .conftest import CREDENTIALS

api = importlib.import_module(f"{PKG}.api")


async def test_user_flow_creates_entry(hass: HomeAssistant, fake_client) -> None:
    result = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {k: f" {v} " for k, v in CREDENTIALS.items()}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"{C.MARKETPLACE_NAME} store"
    assert result["data"] == CREDENTIALS  # whitespace stripped
    assert result["result"].unique_id
    assert C.ACCOUNT_ID_FIELD in result["data"]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (api.MarketplaceAuthError("no"), "invalid_auth"),
        (api.MarketplaceConnectionError("down"), "cannot_connect"),
        (RuntimeError("boom"), "unknown"),
    ],
)
async def test_user_flow_errors_then_recovers(
    hass: HomeAssistant, fake_client, error, expected
) -> None:
    fake_client.validate_error = error
    result = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    fake_client.validate_error = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_duplicate_account_aborts(hass: HomeAssistant, fake_client) -> None:
    first = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    await hass.config_entries.flow.async_configure(first["flow_id"], CREDENTIALS)
    await hass.async_block_till_done()
    second = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        second["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_updates_credentials(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    fake_client.validate_error = api.MarketplaceAuthError("still wrong")
    new = {k: f"{v}-new" for k, v in CREDENTIALS.items()}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["errors"] == {"base": "invalid_auth"}

    fake_client.validate_error = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert dict(config_entry.data) == new


async def test_options_flow(hass: HomeAssistant, fake_client, config_entry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    options = {
        C.CONF_ORDERS_INTERVAL: 15.0,
        C.CONF_INVENTORY_INTERVAL: 120.0,
        C.CONF_OPEN_STATUSES: list(C.DEFAULT_OPEN_STATUSES),
        C.CONF_TO_PICK_STATUSES: [C.ORDER_STATUSES[0]],
        C.CONF_TO_SHIP_STATUSES: list(C.DEFAULT_TO_SHIP_STATUSES),
        C.CONF_FETCH_INBOUND: False,
        C.CONF_INBOUND_STATUSES: list(C.DEFAULT_INBOUND_STATUSES),
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert config_entry.options[C.CONF_ORDERS_INTERVAL] == 15
    orders = config_entry.runtime_data.orders
    assert orders.update_interval.total_seconds() == 15 * 60
    assert orders.mapping.to_pick == (C.ORDER_STATUSES[0],)
    assert config_entry.runtime_data.inventory.update_interval.total_seconds() == 7200


async def test_options_reject_too_short_interval(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                C.CONF_ORDERS_INTERVAL: C.MIN_ORDERS_INTERVAL - 1,
                C.CONF_INVENTORY_INTERVAL: C.DEFAULT_INVENTORY_INTERVAL,
                C.CONF_OPEN_STATUSES: [],
                C.CONF_TO_PICK_STATUSES: [],
                C.CONF_TO_SHIP_STATUSES: [],
                C.CONF_FETCH_INBOUND: True,
                C.CONF_INBOUND_STATUSES: [],
            },
        )
