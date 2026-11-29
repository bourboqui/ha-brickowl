"""Sensors. Identical in ha-bricklink and ha-brickowl."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from . import MarketplaceConfigEntry
from .api import InventorySummary, OrderGroup, OrdersSummary
from .coordinator import InventoryCoordinator, OrdersCoordinator, StatusMapping
from .entity import MarketplaceEntity

PARALLEL_UPDATES = 0

type Value = int | Decimal | datetime | None


@dataclass(frozen=True, kw_only=True)
class OrdersSensorDescription(SensorEntityDescription):
    """Describes a sensor fed by the orders coordinator."""

    group_fn: Callable[[OrdersSummary], OrderGroup | None]
    value_fn: Callable[[OrderGroup], Value]
    attrs_fn: Callable[[OrdersSummary, OrderGroup], dict[str, Any]] | None = None
    monetary: bool = False


@dataclass(frozen=True, kw_only=True)
class InventorySensorDescription(SensorEntityDescription):
    """Describes a sensor fed by the inventory coordinator."""

    value_fn: Callable[[InventorySummary], Value]
    attrs_fn: Callable[[InventorySummary], dict[str, Any]] | None = None
    monetary: bool = False
    # Only create the sensor when this returns True for the first refresh.
    supported_fn: Callable[[InventorySummary], bool] = lambda _: True


def _open(s: OrdersSummary) -> OrderGroup:
    return s.open


def _pick(s: OrdersSummary) -> OrderGroup:
    return s.to_pick


def _ship(s: OrdersSummary) -> OrderGroup:
    return s.to_ship


def _inbound(s: OrdersSummary) -> OrderGroup | None:
    return s.inbound


def _list_attrs(_: OrdersSummary, g: OrderGroup) -> dict[str, Any]:
    return {"orders": g.order_list()}


def _open_attrs(s: OrdersSummary, g: OrderGroup) -> dict[str, Any]:
    return {"by_status": s.by_status, "orders": g.order_list()}


def _inbound_attrs(s: OrdersSummary, g: OrderGroup) -> dict[str, Any]:
    return {"by_status": s.inbound_by_status, "orders": g.order_list()}


def _value_attrs(_: OrdersSummary, g: OrderGroup) -> dict[str, Any]:
    return {"value_by_currency": {k: float(v) for k, v in g.value_by_currency.items()}}


def _last_order_attrs(_: OrdersSummary, g: OrderGroup) -> dict[str, Any]:
    return {"order_id": g.newest_order_id}


def _count(
    key: str, group_fn: Callable[[OrdersSummary], OrderGroup | None], **kw: Any
) -> OrdersSensorDescription:
    return OrdersSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="orders",
        group_fn=group_fn,
        value_fn=lambda g: g.count,
        **kw,
    )


def _lots(
    key: str, group_fn: Callable[[OrdersSummary], OrderGroup | None], **kw: Any
) -> OrdersSensorDescription:
    return OrdersSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="lots",
        group_fn=group_fn,
        value_fn=lambda g: g.lots,
        **kw,
    )


def _pieces(
    key: str, group_fn: Callable[[OrdersSummary], OrderGroup | None], **kw: Any
) -> OrdersSensorDescription:
    return OrdersSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="pieces",
        group_fn=group_fn,
        value_fn=lambda g: g.pieces,
        **kw,
    )


def _value(
    key: str, group_fn: Callable[[OrdersSummary], OrderGroup | None], **kw: Any
) -> OrdersSensorDescription:
    return OrdersSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        monetary=True,
        group_fn=group_fn,
        value_fn=lambda g: g.value,
        attrs_fn=_value_attrs,
        **kw,
    )


ORDER_SENSORS: tuple[OrdersSensorDescription, ...] = (
    _count("open_orders", _open, attrs_fn=_open_attrs),
    _lots("open_order_lots", _open),
    _pieces("open_order_pieces", _open),
    _value("open_order_value", _open),
    _count("to_pick_orders", _pick, attrs_fn=_list_attrs),
    _lots("to_pick_lots", _pick),
    _pieces("to_pick_pieces", _pick),
    _value("to_pick_value", _pick, entity_registry_enabled_default=False),
    _count("to_ship_orders", _ship, attrs_fn=_list_attrs),
    _lots("to_ship_lots", _ship),
    _pieces("to_ship_pieces", _ship),
    _value("to_ship_value", _ship, entity_registry_enabled_default=False),
    OrdersSensorDescription(
        key="last_order",
        translation_key="last_order",
        device_class=SensorDeviceClass.TIMESTAMP,
        group_fn=_open,
        value_fn=lambda g: g.newest,
        attrs_fn=_last_order_attrs,
    ),
    OrdersSensorDescription(
        key="oldest_to_pick",
        translation_key="oldest_to_pick",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_registry_enabled_default=False,
        group_fn=_pick,
        value_fn=lambda g: g.oldest,
    ),
    OrdersSensorDescription(
        key="oldest_to_ship",
        translation_key="oldest_to_ship",
        device_class=SensorDeviceClass.TIMESTAMP,
        group_fn=_ship,
        value_fn=lambda g: g.oldest,
    ),
    _count("inbound_orders", _inbound, attrs_fn=_inbound_attrs),
    _lots("inbound_lots", _inbound, entity_registry_enabled_default=False),
    _pieces("inbound_pieces", _inbound, entity_registry_enabled_default=False),
    _value("inbound_value", _inbound, entity_registry_enabled_default=False),
)


INVENTORY_SENSORS: tuple[InventorySensorDescription, ...] = (
    InventorySensorDescription(
        key="inventory_lots",
        translation_key="inventory_lots",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="lots",
        value_fn=lambda s: s.lots,
    ),
    InventorySensorDescription(
        key="inventory_pieces",
        translation_key="inventory_pieces",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="pieces",
        value_fn=lambda s: s.pieces,
    ),
    InventorySensorDescription(
        key="inventory_value",
        translation_key="inventory_value",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        monetary=True,
        value_fn=lambda s: s.value,
    ),
    InventorySensorDescription(
        key="inventory_cost",
        translation_key="inventory_cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        monetary=True,
        value_fn=lambda s: s.cost,
        attrs_fn=lambda s: {"lots_with_cost": s.lots_with_cost},
        supported_fn=lambda s: s.cost is not None,
    ),
    InventorySensorDescription(
        key="inventory_new_pieces",
        translation_key="inventory_new_pieces",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="pieces",
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.new_pieces,
    ),
    InventorySensorDescription(
        key="inventory_used_pieces",
        translation_key="inventory_used_pieces",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="pieces",
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.used_pieces,
    ),
    InventorySensorDescription(
        key="inventory_unlisted_lots",
        translation_key="inventory_unlisted_lots",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="lots",
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.unlisted_lots,
    ),
    InventorySensorDescription(
        key="inventory_unlisted_pieces",
        translation_key="inventory_unlisted_pieces",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="pieces",
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.unlisted_pieces,
    ),
)


def status_key(status: str) -> str:
    """Return the entity key of the per-status order count sensor."""
    return f"status_{slugify(status)}"


def default_disabled_keys(mapping: StatusMapping) -> set[str]:
    """Return the keys of every sensor that starts out disabled."""
    keys = {
        d.key
        for d in (*ORDER_SENSORS, *INVENTORY_SENSORS)
        if d.entity_registry_enabled_default is False
    }
    keys.update(status_key(s) for s in mapping.store_statuses)
    return keys


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MarketplaceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors for one store."""
    data = entry.runtime_data
    entities: list[SensorEntity] = [
        OrdersSensor(data.orders, entry, d) for d in ORDER_SENSORS
    ]
    entities.extend(
        StatusCountSensor(data.orders, entry, status)
        for status in data.orders.mapping.store_statuses
    )
    entities.extend(
        InventorySensor(data.inventory, data.orders, entry, d)
        for d in INVENTORY_SENSORS
        if d.supported_fn(data.inventory.data)
    )
    async_add_entities(entities)


def _currency(hass: HomeAssistant, orders: OrdersSummary | None) -> str:
    """Store currency: learned from orders, else the HA default."""
    if orders is not None:
        for group in (orders.open, orders.to_pick, orders.to_ship):
            if group.currency:
                return group.currency
    return hass.config.currency


class OrdersSensor(MarketplaceEntity[OrdersCoordinator], SensorEntity):
    """A number derived from a group of orders."""

    entity_description: OrdersSensorDescription

    def __init__(
        self,
        coordinator: OrdersCoordinator,
        entry: MarketplaceConfigEntry,
        description: OrdersSensorDescription,
    ) -> None:
        """Bind the description to the store."""
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def _group(self) -> OrderGroup | None:
        return self.entity_description.group_fn(self.coordinator.data)

    @property
    def available(self) -> bool:
        """Unavailable when the group could not be fetched (e.g. inbound)."""
        return super().available and self._group is not None

    @property
    def native_value(self) -> Value:
        """Return the sensor value."""
        group = self._group
        return None if group is None else self.entity_description.value_fn(group)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency for money sensors."""
        if not self.entity_description.monetary:
            return self.entity_description.native_unit_of_measurement
        group = self._group
        if group is not None and group.currency:
            return group.currency
        return _currency(self.hass, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        group = self._group
        if group is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data, group)


class StatusCountSensor(MarketplaceEntity[OrdersCoordinator], SensorEntity):
    """Number of store orders in one marketplace status."""

    _attr_translation_key = "orders_in_status"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "orders"
    _attr_entity_registry_enabled_default = False

    def __init__(
        self, coordinator: OrdersCoordinator, entry: MarketplaceConfigEntry, status: str
    ) -> None:
        """Bind the sensor to one status."""
        super().__init__(coordinator, entry, status_key(status))
        self._status = status
        self._attr_translation_placeholders = {"status": status}

    @property
    def native_value(self) -> int:
        """Return the number of orders in the status."""
        return self.coordinator.data.by_status.get(self._status, 0)


class InventorySensor(MarketplaceEntity[InventoryCoordinator], SensorEntity):
    """A number derived from the store inventory."""

    entity_description: InventorySensorDescription

    def __init__(
        self,
        coordinator: InventoryCoordinator,
        orders: OrdersCoordinator,
        entry: MarketplaceConfigEntry,
        description: InventorySensorDescription,
    ) -> None:
        """Bind the description to the store."""
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description
        self._orders = orders

    @property
    def native_value(self) -> Value:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the store currency for money sensors."""
        if not self.entity_description.monetary:
            return self.entity_description.native_unit_of_measurement
        return _currency(self.hass, self._orders.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
