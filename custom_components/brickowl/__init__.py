"""Expose marketplace store details as Home Assistant sensors.

Identical in ha-bricklink and ha-brickowl.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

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


async def async_setup_entry(hass: HomeAssistant, entry: MarketplaceConfigEntry) -> bool:
    """Set up the integration from a config entry."""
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
