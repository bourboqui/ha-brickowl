"""Expose marketplace store details as Home Assistant sensors.

Identical in ha-bricklink and ha-brickowl.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, IDENTITY_FIELDS, MARKETPLACE_NAME
from .coordinator import InventoryCoordinator, OrdersCoordinator
from .marketplace import create_client

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR]


@dataclass(slots=True)
class RuntimeData:
    """Objects shared by the platforms of one config entry."""

    client: Any
    orders: OrdersCoordinator
    inventory: InventoryCoordinator


type MarketplaceConfigEntry = ConfigEntry[RuntimeData]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Move entries made before 0.1.4 to IDs that survive reauth."""
    if entry.version > 1:
        # Made by a newer release; refuse rather than guess.
        return False
    if entry.minor_version < 2:
        await _async_migrate_to_entry_id(hass, entry)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def _async_migrate_to_entry_id(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Key the entities and device on the entry ID, not the unique ID.

    Up to 0.1.3 they were keyed on the entry's unique ID, a hash of the
    credentials that changes on reauth. Renaming the registry entries keeps
    their entity IDs, names, areas and history.
    """
    old = entry.unique_id
    if not old or old == entry.entry_id:
        return
    old_prefix, new_prefix = f"{old}_", f"{entry.entry_id}_"

    @callback
    def _rename(reg_entry: er.RegistryEntry) -> dict[str, str] | None:
        if reg_entry.unique_id.startswith(old_prefix):
            return {
                "new_unique_id": new_prefix
                + reg_entry.unique_id.removeprefix(old_prefix)
            }
        return None

    await er.async_migrate_entries(hass, entry.entry_id, _rename)

    devices = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if (DOMAIN, old) in device.identifiers:
            devices.async_update_device(
                device.id, new_identifiers={(DOMAIN, entry.entry_id)}
            )


async def async_setup_entry(hass: HomeAssistant, entry: MarketplaceConfigEntry) -> bool:
    """Set up the integration from a config entry."""
    if missing := [key for key in IDENTITY_FIELDS if not entry.data.get(key)]:
        # Added in a later release (Brick Owl's key name): ask for it.
        raise ConfigEntryAuthFailed(
            f"{MARKETPLACE_NAME} needs {', '.join(missing)} as well as the "
            "credentials; re-enter them under Settings > Devices & services"
        )
    client = create_client(async_get_clientsession(hass), entry.data)
    orders = OrdersCoordinator(hass, entry, client)
    inventory = InventoryCoordinator(hass, entry, client)
    await orders.async_config_entry_first_refresh()
    await inventory.async_config_entry_first_refresh()
    entry.runtime_data = RuntimeData(client=client, orders=orders, inventory=inventory)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: MarketplaceConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
