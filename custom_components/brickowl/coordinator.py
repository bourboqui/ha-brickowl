"""Data update coordinators. Identical in ha-bricklink and ha-brickowl."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    InventorySummary,
    MarketplaceAuthError,
    MarketplaceError,
    MarketplaceRateLimitError,
    OrdersSummary,
    summarize_inventory,
    summarize_orders,
)
from .const import (
    CONF_FETCH_INBOUND,
    CONF_INBOUND_STATUSES,
    CONF_INVENTORY_INTERVAL,
    CONF_OPEN_STATUSES,
    CONF_ORDERS_INTERVAL,
    CONF_TO_PICK_STATUSES,
    CONF_TO_SHIP_STATUSES,
    DEFAULT_INBOUND_STATUSES,
    DEFAULT_INVENTORY_INTERVAL,
    DEFAULT_OPEN_STATUSES,
    DEFAULT_ORDERS_INTERVAL,
    DEFAULT_TO_PICK_STATUSES,
    DEFAULT_TO_SHIP_STATUSES,
    DOMAIN,
    MARKETPLACE_NAME,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class StatusMapping:
    """The user's choice of which marketplace statuses mean what."""

    open: tuple[str, ...]
    to_pick: tuple[str, ...]
    to_ship: tuple[str, ...]
    inbound: tuple[str, ...]
    fetch_inbound: bool

    @classmethod
    def from_options(cls, options: dict[str, Any]) -> StatusMapping:
        """Read the mapping from config entry options, with defaults."""
        return cls(
            open=tuple(options.get(CONF_OPEN_STATUSES, DEFAULT_OPEN_STATUSES)),
            to_pick=tuple(options.get(CONF_TO_PICK_STATUSES, DEFAULT_TO_PICK_STATUSES)),
            to_ship=tuple(options.get(CONF_TO_SHIP_STATUSES, DEFAULT_TO_SHIP_STATUSES)),
            inbound=tuple(options.get(CONF_INBOUND_STATUSES, DEFAULT_INBOUND_STATUSES)),
            fetch_inbound=bool(options.get(CONF_FETCH_INBOUND, True)),
        )

    @property
    def store_statuses(self) -> tuple[str, ...]:
        """Every store-order status any sensor needs, in a stable order."""
        return tuple(dict.fromkeys((*self.open, *self.to_pick, *self.to_ship)))


def _raise_update_error(err: MarketplaceError) -> None:
    if isinstance(err, MarketplaceAuthError):
        raise ConfigEntryAuthFailed(str(err)) from err
    if isinstance(err, MarketplaceRateLimitError):
        raise UpdateFailed(f"{MARKETPLACE_NAME} rate limit reached: {err}") from err
    raise UpdateFailed(f"Error talking to {MARKETPLACE_NAME}: {err}") from err


class OrdersCoordinator(DataUpdateCoordinator[OrdersSummary]):
    """Polls store and inbound orders."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: Any) -> None:
        """Set up the orders coordinator from the entry options."""
        minutes = entry.options.get(CONF_ORDERS_INTERVAL, DEFAULT_ORDERS_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} orders",
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client
        self.mapping = StatusMapping.from_options(dict(entry.options))
        self._inbound_warned = False

    async def _async_update_data(self) -> OrdersSummary:
        try:
            store = await self.client.async_get_store_orders(
                self.mapping.store_statuses
            )
        except MarketplaceError as err:
            _raise_update_error(err)
            raise  # unreachable; keeps type checkers happy

        inbound = None
        if self.mapping.fetch_inbound:
            try:
                inbound = await self.client.async_get_inbound_orders(
                    self.mapping.inbound
                )
            except MarketplaceAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except MarketplaceError as err:
                # Inbound is best-effort: never take the store sensors down.
                if not self._inbound_warned:
                    _LOGGER.warning(
                        "Could not read inbound (purchase) orders from %s: %s",
                        MARKETPLACE_NAME,
                        err,
                    )
                    self._inbound_warned = True
            else:
                self._inbound_warned = False

        return summarize_orders(
            store,
            inbound,
            open_statuses=self.mapping.open,
            to_pick_statuses=self.mapping.to_pick,
            to_ship_statuses=self.mapping.to_ship,
            inbound_statuses=self.mapping.inbound,
        )


class InventoryCoordinator(DataUpdateCoordinator[InventorySummary]):
    """Polls the store inventory on its own, slower schedule."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: Any) -> None:
        """Set up the inventory coordinator from the entry options."""
        minutes = entry.options.get(CONF_INVENTORY_INTERVAL, DEFAULT_INVENTORY_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} inventory",
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client

    async def _async_update_data(self) -> InventorySummary:
        try:
            lots = await self.client.async_get_inventory()
        except MarketplaceError as err:
            _raise_update_error(err)
            raise
        return summarize_inventory(lots)
