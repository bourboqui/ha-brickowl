"""Setup, sensor, button and diagnostics tests. Identical in both repos."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
import importlib

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import slugify
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from .common import PKG, C
from .conftest import CREDENTIALS, OPEN_ONLY, PICK, SHIP

api = importlib.import_module(f"{PKG}.api")


def _eid(hass: HomeAssistant, entry, key: str, platform: str = "sensor") -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, C.DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert entity_id, f"no entity for {key}"
    return entity_id


def _state(hass: HomeAssistant, entry, key: str):
    return hass.states.get(_eid(hass, entry, key))


async def _setup(hass: HomeAssistant, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_sensors(hass: HomeAssistant, fake_client, config_entry) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    assert _state(hass, config_entry, "open_orders").state == "4"
    attrs = _state(hass, config_entry, "open_orders").attributes
    assert attrs["by_status"] == {PICK: 2, SHIP: 1, OPEN_ONLY: 1}
    assert [o["order_id"] for o in attrs["orders"]] == ["1004", "1002", "1001", "1003"]
    assert "buyer_name" not in attrs["orders"][0]
    assert attrs["attribution"] == C.ATTRIBUTION

    assert _state(hass, config_entry, "open_order_pieces").state == "66"
    value = _state(hass, config_entry, "open_order_value")
    assert value.state == "45.75"
    assert value.attributes["unit_of_measurement"] == "USD"

    assert _state(hass, config_entry, "to_pick_orders").state == "2"
    assert _state(hass, config_entry, "to_pick_lots").state == "4"
    assert _state(hass, config_entry, "to_ship_orders").state == "1"
    assert _state(hass, config_entry, "to_ship_pieces").state == "50"
    assert (
        _state(hass, config_entry, "oldest_to_ship").state
        == "2026-11-18T12:00:00+00:00"
    )
    last = _state(hass, config_entry, "last_order")
    assert last.attributes["order_id"] == "1004"
    assert _state(hass, config_entry, "inbound_orders").state == "1"

    assert _state(hass, config_entry, "inventory_lots").state == "3"
    assert _state(hass, config_entry, "inventory_pieces").state == "115"
    assert _state(hass, config_entry, "inventory_value").state == "30.00"
    cost = _state(hass, config_entry, "inventory_cost")
    assert cost.state == "4.50"
    assert cost.attributes["unit_of_measurement"] == "USD"


async def test_no_orders_shows_zero(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    """With nothing open, counts and values are 0; order times are unknown."""
    hass.config.currency = "USD"
    fake_client.store_orders = []
    await _setup(hass, config_entry)

    for key in (
        "open_orders",
        "open_order_lots",
        "open_order_pieces",
        "to_pick_orders",
        "to_pick_lots",
        "to_pick_pieces",
        "to_ship_orders",
        "to_ship_lots",
        "to_ship_pieces",
    ):
        assert _state(hass, config_entry, key).state == "0", key
    value = _state(hass, config_entry, "open_order_value")
    assert float(value.state) == 0
    assert value.attributes["unit_of_measurement"] == "USD"
    for key in ("last_order", "oldest_to_ship"):
        assert _state(hass, config_entry, key).state == STATE_UNKNOWN, key


async def test_value_without_order_currency(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    """Brick Owl's order list has amounts but no currency."""
    hass.config.currency = "USD"
    fake_client.store_orders = [
        replace(o, currency=None) for o in fake_client.store_orders
    ]
    await _setup(hass, config_entry)

    value = _state(hass, config_entry, "open_order_value")
    assert value.state == "45.75"
    assert value.attributes["unit_of_measurement"] == "USD"


@pytest.mark.parametrize(
    "key",
    [
        "to_pick_value",
        "to_ship_value",
        "oldest_to_pick",
        "inbound_lots",
        "inbound_pieces",
        "inbound_value",
        "inventory_new_pieces",
        "inventory_used_pieces",
        "inventory_unlisted_lots",
        "inventory_unlisted_pieces",
    ],
)
async def test_rarely_used_sensors_disabled_by_default(
    hass: HomeAssistant, fake_client, config_entry, key: str
) -> None:
    await _setup(hass, config_entry)
    entry = er.async_get(hass).async_get(_eid(hass, config_entry, key))
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(entry.entity_id) is None


async def test_status_sensors_cover_mapped_statuses(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    await _setup(hass, config_entry)
    registry = er.async_get(hass)
    status_entries = [
        e
        for e in er.async_entries_for_config_entry(registry, config_entry.entry_id)
        if e.unique_id.startswith(f"{config_entry.entry_id}_status_")
    ]
    expected = (
        set(C.DEFAULT_OPEN_STATUSES)
        | set(C.DEFAULT_TO_PICK_STATUSES)
        | set(C.DEFAULT_TO_SHIP_STATUSES)
    )
    assert len(status_entries) == len(expected)
    assert all(
        e.disabled_by is er.RegistryEntryDisabler.INTEGRATION for e in status_entries
    )


async def test_status_sensor_value(
    hass: HomeAssistant,
    fake_client,
    config_entry,
    entity_registry_enabled_by_default: None,
) -> None:
    await _setup(hass, config_entry)
    assert _state(hass, config_entry, f"status_{slugify(PICK)}").state == "2"
    assert _state(hass, config_entry, "inventory_unlisted_lots").state == "1"


async def test_fetches_only_mapped_statuses(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    await _setup(hass, config_entry)
    store_calls = [s for kind, s in fake_client.calls if kind == "store"]
    assert set(store_calls[0]) == set(C.DEFAULT_OPEN_STATUSES) | set(
        C.DEFAULT_TO_PICK_STATUSES
    ) | set(C.DEFAULT_TO_SHIP_STATUSES)
    inbound_calls = [s for kind, s in fake_client.calls if kind == "inbound"]
    assert inbound_calls == [tuple(C.DEFAULT_INBOUND_STATUSES)]


async def test_inbound_failure_only_affects_inbound(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    fake_client.inbound_error = api.MarketplaceNotSupportedError("404")
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    assert _state(hass, config_entry, "inbound_orders").state == STATE_UNAVAILABLE
    assert _state(hass, config_entry, "open_orders").state == "4"


async def test_inbound_disabled_skips_calls(hass: HomeAssistant, fake_client) -> None:
    config_entry = MockConfigEntry(
        domain=C.DOMAIN,
        title="store",
        unique_id="test-account",
        data=CREDENTIALS,
        minor_version=2,
        options={C.CONF_FETCH_INBOUND: False},
    )
    await _setup(hass, config_entry)
    assert not [c for c in fake_client.calls if c[0] == "inbound"]
    assert _state(hass, config_entry, "inbound_orders").state == STATE_UNAVAILABLE


async def test_no_cost_sensor_without_cost_data(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    fake_client.lots = [replace(lot, unit_cost=None) for lot in fake_client.lots]
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert (
        er.async_get(hass).async_get_entity_id(
            "sensor", C.DOMAIN, f"{config_entry.entry_id}_inventory_cost"
        )
        is None
    )


async def test_setup_retries_when_marketplace_down(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    fake_client.store_error = api.MarketplaceConnectionError("down")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    fake_client.store_error = api.MarketplaceAuthError("401")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]


async def test_polling_and_recovery(
    hass: HomeAssistant,
    fake_client,
    config_entry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, config_entry)
    fake_client.store_error = api.MarketplaceRateLimitError("429")
    freezer.tick(timedelta(minutes=C.DEFAULT_ORDERS_INTERVAL))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, config_entry, "open_orders").state == STATE_UNAVAILABLE
    # Inventory is on its own schedule and unaffected.
    assert _state(hass, config_entry, "inventory_lots").state == "3"

    fake_client.store_error = None
    fake_client.store_orders = fake_client.store_orders[:1]
    freezer.tick(timedelta(minutes=C.DEFAULT_ORDERS_INTERVAL))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, config_entry, "open_orders").state == "1"


async def test_refresh_buttons(
    hass: HomeAssistant,
    fake_client,
    config_entry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, config_entry)
    fake_client.calls.clear()
    fake_client.lots = fake_client.lots[:1]

    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _eid(hass, config_entry, "refresh_inventory", "button")},
        blocking=True,
    )
    freezer.tick(timedelta(seconds=15))  # past the request_refresh debounce
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert ("inventory", ()) in fake_client.calls
    assert _state(hass, config_entry, "inventory_lots").state == "1"

    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _eid(hass, config_entry, "refresh_orders", "button")},
        blocking=True,
    )
    freezer.tick(timedelta(seconds=15))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert any(kind == "store" for kind, _ in fake_client.calls)


async def _press(hass: HomeAssistant, entry, key: str) -> None:
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _eid(hass, entry, key, "button")},
        blocking=True,
    )
    await hass.async_block_till_done()


def _disabled_sensors(hass: HomeAssistant, entry) -> set[str]:
    return {
        e.unique_id.removeprefix(f"{entry.entry_id}_")
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "sensor" and e.disabled_by is not None
    }


async def test_show_all_then_hide_optional_sensors(
    hass: HomeAssistant,
    fake_client,
    config_entry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, config_entry)
    registry = er.async_get(hass)
    default_off = _disabled_sensors(hass, config_entry)
    assert "to_pick_value" in default_off
    assert f"status_{slugify(PICK)}" in default_off

    # The user also turned off a default sensor and hid another.
    registry.async_update_entity(
        _eid(hass, config_entry, "open_orders"),
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    registry.async_update_entity(
        _eid(hass, config_entry, "inventory_lots"),
        hidden_by=er.RegistryEntryHider.USER,
    )

    await _press(hass, config_entry, "show_all_sensors")
    assert _disabled_sensors(hass, config_entry) == set()
    assert (
        registry.async_get(_eid(hass, config_entry, "inventory_lots")).hidden_by is None
    )

    # Home Assistant reloads the entry after entities are enabled.
    freezer.tick(timedelta(seconds=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED
    assert _state(hass, config_entry, "to_pick_value").state == "14.50"
    assert _state(hass, config_entry, f"status_{slugify(PICK)}").state == "2"

    await _press(hass, config_entry, "hide_optional_sensors")
    # Only the default-off sensors go back; open_orders stays on.
    assert _disabled_sensors(hass, config_entry) == default_off
    assert hass.states.get(_eid(hass, config_entry, "to_pick_value")) is None
    assert _state(hass, config_entry, "open_orders").state == "4"


async def test_visibility_buttons_are_config_entities(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    await _setup(hass, config_entry)
    registry = er.async_get(hass)
    for key in ("show_all_sensors", "hide_optional_sensors"):
        entry = registry.async_get(_eid(hass, config_entry, key, "button"))
        assert entry.entity_category == "config"


async def test_unload(hass: HomeAssistant, fake_client, config_entry) -> None:
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_diagnostics_redacts_credentials(
    hass: HomeAssistant, hass_client, fake_client, config_entry
) -> None:
    await _setup(hass, config_entry)
    diag = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    text = str(diag)
    for key in (*C.IDENTITY_FIELDS, *C.CREDENTIAL_FIELDS):
        assert f"test-{key}" not in text
    assert diag["orders"]["open"]["count"] == 4
    assert diag["inventory"]["summary"]["lots"] == "3"


async def test_reauth_keeps_entities_and_device(
    hass: HomeAssistant, fake_client, config_entry
) -> None:
    """New credentials change the entry's unique ID but no entity or device."""
    await _setup(hass, config_entry)
    entities = er.async_get(hass)
    before = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(entities, config_entry.entry_id)
    }
    devices = dr.async_get(hass)
    [device] = dr.async_entries_for_config_entry(devices, config_entry.entry_id)
    assert device.identifiers == {(C.DOMAIN, config_entry.entry_id)}

    result = await config_entry.start_reauth_flow(hass)
    new = {k: f"{v}-new" for k, v in CREDENTIALS.items()}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert config_entry.unique_id != "test-account"
    assert config_entry.state is ConfigEntryState.LOADED

    after = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(entities, config_entry.entry_id)
    }
    assert after == before
    assert dr.async_entries_for_config_entry(devices, config_entry.entry_id) == [
        devices.async_get(device.id)
    ]
    assert _state(hass, config_entry, "open_orders").state == "4"


async def test_migrates_ids_from_unique_id_to_entry_id(
    hass: HomeAssistant, fake_client
) -> None:
    """Entries from 0.1.3 and earlier keep their entities after the update."""
    old = "0123456789abcdef"
    entry = MockConfigEntry(
        domain=C.DOMAIN,
        title=f"{C.MARKETPLACE_NAME} store",
        unique_id=old,
        data=CREDENTIALS,
        minor_version=1,
    )
    entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(C.DOMAIN, old)},
        name=entry.title,
    )
    devices.async_update_device(device.id, area_id="office")
    entities = er.async_get(hass)
    renamed = entities.async_get_or_create(
        "sensor",
        C.DOMAIN,
        f"{old}_open_orders",
        config_entry=entry,
        device_id=device.id,
        suggested_object_id="my_open_orders",
    )
    entities.async_update_entity(renamed.entity_id, name="Orders waiting")

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.minor_version == 2
    assert entry.unique_id == old

    migrated = entities.async_get(renamed.entity_id)
    assert migrated.unique_id == f"{entry.entry_id}_open_orders"
    assert migrated.name == "Orders waiting"
    assert hass.states.get(renamed.entity_id).state == "4"
    assert not [
        e
        for e in er.async_entries_for_config_entry(entities, entry.entry_id)
        if e.unique_id.startswith(f"{old}_")
    ]

    device = devices.async_get(device.id)
    assert device.identifiers == {(C.DOMAIN, entry.entry_id)}
    assert device.area_id == "office"
    assert dr.async_entries_for_config_entry(devices, entry.entry_id) == [device]


async def test_refuses_entry_from_newer_version(
    hass: HomeAssistant, fake_client
) -> None:
    entry = MockConfigEntry(
        domain=C.DOMAIN, title="store", unique_id="x", data=CREDENTIALS, version=2
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


@pytest.mark.skipif(not C.IDENTITY_FIELDS, reason="no identity fields")
async def test_missing_identity_field_starts_reauth(
    hass: HomeAssistant, fake_client
) -> None:
    """Entries made before an identity field existed are asked for it."""
    old_data = {k: v for k, v in CREDENTIALS.items() if k not in C.IDENTITY_FIELDS}
    entry = MockConfigEntry(
        domain=C.DOMAIN,
        title="store",
        unique_id="test-account",
        data=old_data,
        minor_version=2,
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"

    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], CREDENTIALS
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert dict(entry.data) == CREDENTIALS
    assert entry.state is ConfigEntryState.LOADED
