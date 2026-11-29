"""Refresh and sensor visibility buttons. Identical in both repos."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import MarketplaceConfigEntry
from .coordinator import OrdersCoordinator
from .entity import MarketplaceEntity
from .sensor import default_disabled_keys

PARALLEL_UPDATES = 0

# Entities a user or this integration switched off. Others (a disabled
# device or config entry) are left alone.
_SHOWABLE = (er.RegistryEntryDisabler.USER, er.RegistryEntryDisabler.INTEGRATION)
_UNHIDEABLE = (er.RegistryEntryHider.USER, er.RegistryEntryHider.INTEGRATION)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MarketplaceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the refresh and sensor visibility buttons."""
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
            ShowAllSensorsButton(data.orders, entry),
            HideOptionalSensorsButton(data.orders, entry),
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


class _VisibilityButton(MarketplaceEntity[OrdersCoordinator], ButtonEntity):
    """Base for the buttons that change which sensors are shown."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: OrdersCoordinator, entry: MarketplaceConfigEntry
    ) -> None:
        """Bind the button to the store."""
        super().__init__(coordinator, entry, self.entity_description.key)
        self._entry = entry
        self._prefix = f"{entry.unique_id or entry.entry_id}_"

    @property
    def available(self) -> bool:
        """Stay pressable even when the last refresh failed."""
        return True

    def _sensors(self) -> list[er.RegistryEntry]:
        registry = er.async_get(self.hass)
        return [
            e
            for e in er.async_entries_for_config_entry(registry, self._entry.entry_id)
            if e.domain == "sensor"
        ]


class ShowAllSensorsButton(_VisibilityButton):
    """Enable and unhide every sensor of the store.

    Home Assistant reloads the integration about 30 seconds after an entity
    is enabled; the sensors appear then.
    """

    entity_description = ButtonEntityDescription(
        key="show_all_sensors", translation_key="show_all_sensors", icon="mdi:eye"
    )

    async def async_press(self) -> None:
        """Enable and unhide the sensors."""
        registry = er.async_get(self.hass)
        for sensor in self._sensors():
            changes: dict[str, Any] = {}
            if sensor.disabled_by in _SHOWABLE:
                changes["disabled_by"] = None
            if sensor.hidden_by in _UNHIDEABLE:
                changes["hidden_by"] = None
            if changes:
                registry.async_update_entity(sensor.entity_id, **changes)


class HideOptionalSensorsButton(_VisibilityButton):
    """Disable again the sensors that start out disabled."""

    entity_description = ButtonEntityDescription(
        key="hide_optional_sensors",
        translation_key="hide_optional_sensors",
        icon="mdi:eye-off",
    )

    async def async_press(self) -> None:
        """Disable the sensors that are off by default."""
        registry = er.async_get(self.hass)
        keys = default_disabled_keys(self.coordinator.mapping)
        for sensor in self._sensors():
            key = sensor.unique_id.removeprefix(self._prefix)
            if key in keys and sensor.disabled_by is None:
                registry.async_update_entity(
                    sensor.entity_id,
                    disabled_by=er.RegistryEntryDisabler.INTEGRATION,
                )
