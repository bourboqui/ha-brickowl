"""Async Brick Owl API v1 client. No Home Assistant imports.

Docs: https://www.brickowl.com/api_docs
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import logging
from typing import Any

import aiohttp

from .errors import (
    MarketplaceAuthError,
    MarketplaceConnectionError,
    MarketplaceError,
    MarketplaceNotSupportedError,
    MarketplaceRateLimitError,
)
from .models import Lot, Order

_LOGGER = logging.getLogger(__name__)

BASE_URL = "https://api.brickowl.com/v1"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=60)

# Brick Owl order statuses (name -> status_id), in workflow order.
STATUS_IDS: dict[str, str] = {
    "Awaiting Payment": "1",
    "Payment Received": "2",
    "Processing": "3",
    "Processed": "4",
    "Shipped": "5",
    "Cancelled": "6",
    "On Hold": "8",
    "Pending Cancellation": "9",
}
ORDER_STATUSES: tuple[str, ...] = tuple(STATUS_IDS)
_STATUS_NAMES = {v: k for k, v in STATUS_IDS.items()}

# Inventory endpoint, with the older name as a fallback. Which one a store
# key can use has not been confirmed against live data yet.
INVENTORY_ENDPOINTS: tuple[str, ...] = ("inventory/list", "lot/list")


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        return None


def _datetime(iso: Any, epoch: Any) -> datetime | None:
    if isinstance(iso, str) and iso:
        try:
            return datetime.fromisoformat(iso)
        except ValueError:
            pass
    seconds = _int(epoch)
    return datetime.fromtimestamp(seconds, UTC) if seconds else None


def _first(raw: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if raw.get(key) not in (None, ""):
            return raw[key]
    return None


def parse_order(raw: Mapping[str, Any], requested_status: str | None = None) -> Order:
    """Normalize one order from order/list or order/view.

    The list endpoint may omit fields that order/view has, so every field
    falls back to alternatives and finally to None.
    """
    status = raw.get("status")
    if status not in STATUS_IDS:
        status = _STATUS_NAMES.get(str(raw.get("status_id", "")), requested_status)
    return Order(
        order_id=str(raw["order_id"]),
        status=str(status or ""),
        date_ordered=_datetime(
            raw.get("iso_order_time"), _first(raw, "order_time", "order_date")
        ),
        date_status_changed=_datetime(
            raw.get("iso_updated_time"), raw.get("updated_time")
        ),
        lots=_int(raw.get("total_lots")),
        pieces=_int(raw.get("total_quantity")),
        subtotal=_decimal(_first(raw, "sub_total", "base_order_total")),
        grand_total=_decimal(_first(raw, "base_order_total", "payment_total")),
        currency=_first(raw, "base_currency", "payment_currency"),
    )


def parse_lot(raw: Mapping[str, Any]) -> Lot:
    """Normalize one lot from inventory/list (or lot/list)."""
    condition_raw = str(_first(raw, "full_con", "con", "condition") or "").lower()
    condition = (
        "new"
        if condition_raw.startswith("new")
        else "used"
        if condition_raw.startswith("used")
        else None
    )
    for_sale = raw.get("for_sale")
    return Lot(
        lot_id=str(raw["lot_id"]),
        quantity=_int(_first(raw, "qty", "quantity")) or 0,
        unit_price=_decimal(raw.get("price")),
        unit_cost=_decimal(raw.get("my_cost")),
        condition=condition,
        listed=for_sale is None or str(for_sale).lower() not in ("0", "false"),
    )


class BrickOwlClient:
    """Minimal read-only Brick Owl API client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        api_key: str,
        base_url: str = BASE_URL,
    ) -> None:
        """Store the session and the API key."""
        self._session = session
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    async def _get(self, path: str, params: Mapping[str, str] | None = None) -> Any:
        """GET a path and return the decoded JSON payload."""
        url = f"{self._base_url}/{path.lstrip('/')}"
        query = {**(params or {}), "key": self._api_key}
        try:
            async with self._session.get(
                url, params=query, timeout=REQUEST_TIMEOUT
            ) as resp:
                if resp.status == 429:
                    raise MarketplaceRateLimitError("HTTP 429 from Brick Owl")
                if resp.status in (401, 403):
                    raise MarketplaceAuthError(f"HTTP {resp.status} from Brick Owl")
                if resp.status == 404:
                    raise MarketplaceNotSupportedError(f"{path} returned 404")
                if resp.status >= 400:
                    raise MarketplaceConnectionError(
                        f"HTTP {resp.status} from Brick Owl"
                    )
                body = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MarketplaceConnectionError(str(err)) from err
        except ValueError as err:
            raise MarketplaceConnectionError("Brick Owl returned invalid JSON") from err

        # Brick Owl has no fixed error envelope; errors arrive as {"error": ...}.
        if isinstance(body, dict) and "error" in body:
            message = str(body["error"])
            if "key" in message.lower() or "auth" in message.lower():
                raise MarketplaceAuthError(f"Brick Owl: {message}")
            raise MarketplaceError(f"Brick Owl: {message}")
        return body

    async def _get_orders(
        self, statuses: Iterable[str], extra: Mapping[str, str]
    ) -> list[Order]:
        orders: dict[str, Order] = {}
        for status in dict.fromkeys(statuses):
            status_id = STATUS_IDS.get(status)
            if status_id is None:
                continue
            data = await self._get("order/list", {**extra, "status": status_id})
            for raw in data or []:
                order = parse_order(raw, requested_status=status)
                # Filter locally too, in case the API ignores the status filter.
                if order.status == status:
                    orders[order.order_id] = order
        return list(orders.values())

    async def async_get_store_orders(self, statuses: Iterable[str]) -> list[Order]:
        """Return orders received as a seller, in the given statuses."""
        return await self._get_orders(statuses, {})

    async def async_get_inbound_orders(self, statuses: Iterable[str]) -> list[Order]:
        """Return orders placed as a buyer, in the given statuses.

        Uses ``list_type=customer``, which has not been confirmed against
        live data yet.
        """
        return await self._get_orders(statuses, {"list_type": "customer"})

    async def async_get_inventory(self) -> list[Lot]:
        """Return every lot in the store."""
        last_error: MarketplaceNotSupportedError | None = None
        for endpoint in INVENTORY_ENDPOINTS:
            try:
                data = await self._get(endpoint)
            except MarketplaceNotSupportedError as err:
                last_error = err
                continue
            return [parse_lot(raw) for raw in data or []]
        assert last_error is not None
        raise last_error

    async def async_validate(self) -> None:
        """Make one cheap call that fails if the key is wrong."""
        await self._get("order/list", {"status": STATUS_IDS["Awaiting Payment"]})
