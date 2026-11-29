"""Base entity. Identical in ha-bricklink and ha-brickowl."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import ATTRIBUTION, DOMAIN, MARKETPLACE_NAME


class MarketplaceEntity[CoordinatorT: DataUpdateCoordinator[Any]](
    CoordinatorEntity[CoordinatorT]
):
    """Groups every entity of one store under a single service device."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: CoordinatorT, entry: ConfigEntry, key: str) -> None:
        """Attach the entity to the store device."""
        super().__init__(coordinator)
        # Keyed on the entry ID, which never changes; the entry's unique ID
        # follows the credentials and changes on reauth.
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MARKETPLACE_NAME,
            entry_type=DeviceEntryType.SERVICE,
        )
