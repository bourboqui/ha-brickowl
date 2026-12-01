"""Diagnostics download. Identical in ha-bricklink and ha-brickowl."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import MarketplaceConfigEntry
from .const import CREDENTIAL_FIELDS, IDENTITY_FIELDS


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MarketplaceConfigEntry
) -> dict[str, Any]:
    """Return counts and settings, never credentials or order lists."""
    data = entry.runtime_data
    orders = data.orders.data
    inventory = data.inventory.data

    def group(g: Any) -> dict[str, Any] | None:
        if g is None:
            return None
        return {
            "count": g.count,
            "lots": g.lots,
            "pieces": g.pieces,
            "currencies": sorted(g.value_by_currency),
        }

    return {
        "entry": {
            "data": async_redact_data(
                dict(entry.data), {*CREDENTIAL_FIELDS, *IDENTITY_FIELDS}
            ),
            "options": dict(entry.options),
        },
        "orders": {
            "last_update_success": data.orders.last_update_success,
            "open": group(orders.open) if orders else None,
            "to_pick": group(orders.to_pick) if orders else None,
            "to_ship": group(orders.to_ship) if orders else None,
            "inbound": group(orders.inbound) if orders else None,
            "by_status": orders.by_status if orders else None,
        },
        "inventory": {
            "last_update_success": data.inventory.last_update_success,
            "summary": (
                {k: str(v) for k, v in asdict(inventory).items()} if inventory else None
            ),
        },
    }
