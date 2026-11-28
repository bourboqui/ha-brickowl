"""Manual refresh buttons. Identical in ha-bricklink and ha-brickowl."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import MarketplaceConfigEntry
from .entity import MarketplaceEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MarketplaceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create one refresh button per coordinator."""
    data = entry.runtime_data
    async_add_entities(
        [
            RefreshButton(
                data.orders,
                entry,
                ButtonEntityDescription(
                    key="refresh_orders", translation_key="refresh_orders"
                ),
            ),
            RefreshButton(
                data.inventory,
                entry,
                ButtonEntityDescription(
                    key="refresh_inventory", translation_key="refresh_inventory"
                ),
            ),
        ]
    )


class RefreshButton(MarketplaceEntity[DataUpdateCoordinator[Any]], ButtonEntity):
    """Fetch fresh data now instead of waiting for the next poll."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[Any],
        entry: MarketplaceConfigEntry,
        description: ButtonEntityDescription,
    ) -> None:
        """Bind the button to a coordinator."""
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Stay pressable even when the last refresh failed."""
        return True

    async def async_press(self) -> None:
        """Refresh the coordinator (debounced by Home Assistant)."""
        await self.coordinator.async_request_refresh()
