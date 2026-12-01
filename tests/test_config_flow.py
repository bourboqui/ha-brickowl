"""Config and options flow tests. Identical in both repos."""

from __future__ import annotations

import importlib

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import probatio as vol
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .common import PKG, C
from .conftest import CREDENTIALS, TEST_PUBLIC_IP

api = importlib.import_module(f"{PKG}.api")
flow_mod = importlib.import_module(f"{PKG}.config_flow")


async def test_form_links_credentials_page_and_shows_ip(
    hass: HomeAssistant, fake_client, public_ip_lookup
) -> None:
    result = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    placeholders = result["description_placeholders"]
    assert placeholders["credentials_url"] == C.CREDENTIALS_URL
    if C.SHOW_PUBLIC_IP:
        assert placeholders["public_ip"] == TEST_PUBLIC_IP
    else:
        assert placeholders["public_ip"] == flow_mod.PUBLIC_IP_UNKNOWN
        public_ip_lookup.assert_not_called()

    # Showing the form again (after an error) reuses the first lookup.
    fake_client.validate_error = api.MarketplaceAuthError("bad")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["errors"] == {"base": "invalid_auth"}
    assert public_ip_lookup.call_count == (1 if C.SHOW_PUBLIC_IP else 0)


def _assert_all_masked(result, identity_prefilled: bool = False) -> None:
    """Credentials are masked and empty; identity fields are plain text."""
    schema = result["data_schema"].schema
    assert [str(key) for key in schema] == [*C.IDENTITY_FIELDS, *C.CREDENTIAL_FIELDS]
    for key, selector in schema.items():
        if str(key) in C.IDENTITY_FIELDS:
            assert selector.config["type"] == "text", key
            if identity_prefilled:
                assert key.default() == CREDENTIALS[str(key)], key
        else:
            assert selector.config["type"] == "password", key
            assert key.default is vol.UNDEFINED, key


async def test_credentials_are_masked(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    result = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    _assert_all_masked(result)
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    _assert_all_masked(result, identity_prefilled=True)


@pytest.mark.skipif(not C.IDENTITY_FIELDS, reason="no identity fields")
async def test_identity_field_required(hass: HomeAssistant, fake_client) -> None:
    result = await hass.config_entries.flow.async_init(
        C.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    blank = {**CREDENTIALS, **dict.fromkeys(C.IDENTITY_FIELDS, "  ")}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], blank)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == dict.fromkeys(C.IDENTITY_FIELDS, "required")
    assert not fake_client.calls


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"text": "198.51.100.23\n"}, "198.51.100.23"),
        ({"text": "<html>not an address</html>"}, None),
        ({"status": 503}, None),
        ({"exc": TimeoutError()}, None),
    ],
)
async def test_public_ip_lookup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kwargs, expected
) -> None:
    aioclient_mock.get(flow_mod.PUBLIC_IP_URL, **kwargs)
    session = async_get_clientsession(hass)
    assert await flow_mod.async_lookup_public_ip(session) == expected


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
