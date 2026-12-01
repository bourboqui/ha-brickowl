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
# Keep the version in step with manifest.json (a test checks this).
VERSION = "0.1.4.1"
# Brick Owl requires the User-Agent to match the name given to the API key,
# so callers pass that name; this is only the fallback.
USER_AGENT = f"ha-brickowl/{VERSION} (+https://github.com/bourboqui/ha-brickowl)"
# order/list returns at most 500 orders by default; 5,000 is the maximum.
ORDER_LIST_LIMIT = 5000

# Brick Owl order status names, in workflow order (IDs 0-8 in Brick Owl's
# docs). Orders are matched by name, so the numeric status_id never matters.
ORDER_STATUSES: tuple[str, ...] = (
    "Pending",
    "Payment Submitted",
    "Payment Received",
    "Processing",
    "Processed",
    "Shipped",
    "Received",
    "On Hold",
    "Cancelled",
)

# inventory/list returns only lots that are for sale unless active_only=0.
# Confirmed against a live store on 2026-11-28 (lot/* methods return 404).
INVENTORY_PARAMS: dict[str, str] = {"active_only": "0"}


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


def _datetime(*values: Any) -> datetime | None:
    """Return the first value that parses as a time.

    Accepts ISO 8601 strings, "YYYY-MM-DD HH:MM:SS" (taken as UTC) and Unix
    epoch seconds, since Brick Owl uses all of them across endpoints.
    """
    for value in values:
        if value is None or value == "":
            continue
        text = str(value).strip()
        if text.isdigit():
            return datetime.fromtimestamp(int(text), UTC)
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            continue
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def _first(raw: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if raw.get(key) not in (None, ""):
            return raw[key]
    return None


def parse_order(raw: Mapping[str, Any]) -> Order:
    """Normalize one order from order/list or order/view.

    order/list returns only order_id, order_date, status, status_id,
    total_lots, total_quantity and base_order_total; order/view has more.
    Every field falls back to alternatives and finally to None.
    """
    return Order(
        order_id=str(raw["order_id"]),
        status=str(raw.get("status") or ""),
        date_ordered=_datetime(
            raw.get("iso_order_time"), raw.get("order_time"), raw.get("order_date")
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
    """Normalize one lot from inventory/list.

    ``con`` is "new" or "used"; ``full_con`` adds a grade ("usedg"). ``price``
    is the current asking price after any store sale; ``base_price`` is the
    price before it. ``my_cost`` is null unless the seller fills it in.
    """
    condition_raw = str(_first(raw, "con", "full_con", "condition") or "").lower()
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
        unit_price=_decimal(_first(raw, "final_price", "price")),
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
        user_agent: str = USER_AGENT,
        base_url: str = BASE_URL,
    ) -> None:
        """Store the session, the API key and the key's name."""
        self._session = session
        self._api_key = api_key
        self._user_agent = user_agent
        self._base_url = base_url.rstrip("/")

    async def _get(self, path: str, params: Mapping[str, str] | None = None) -> Any:
        """GET a path and return the decoded JSON payload."""
        url = f"{self._base_url}/{path.lstrip('/')}"
        query = {**(params or {}), "key": self._api_key}
        try:
            async with self._session.get(
                url,
                params=query,
                headers={"User-Agent": self._user_agent},
                timeout=REQUEST_TIMEOUT,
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
        """Read the whole order list once and keep the wanted statuses.

        One unfiltered call replaces one call per status, which matters
        because order/list has a quota of 2,000 calls a day. The list is
        capped at ORDER_LIST_LIMIT orders; past that, the oldest are missed.
        """
        wanted = set(statuses)
        if not wanted:
            return []
        data = await self._get("order/list", {**extra, "limit": str(ORDER_LIST_LIMIT)})
        if len(data or []) >= ORDER_LIST_LIMIT:
            _LOGGER.warning(
                "Brick Owl returned the maximum of %s orders; older orders "
                "may be missing from the counts",
                ORDER_LIST_LIMIT,
            )
        orders = (parse_order(raw) for raw in data or [])
        return list({o.order_id: o for o in orders if o.status in wanted}.values())

    async def async_get_store_orders(self, statuses: Iterable[str]) -> list[Order]:
        """Return orders received as a seller, in the given statuses."""
        return await self._get_orders(statuses, {})

    async def async_get_inbound_orders(self, statuses: Iterable[str]) -> list[Order]:
        """Return orders placed as a buyer, in the given statuses.

        Uses ``list_type=customer``. Live data showed Brick Owl recognises
        it (it returned a different list from the store's), but the test
        account had no purchases, so the contents are unconfirmed.
        """
        return await self._get_orders(statuses, {"list_type": "customer"})

    async def async_get_inventory(self) -> list[Lot]:
        """Return every lot in the store, listed or not."""
        data = await self._get("inventory/list", INVENTORY_PARAMS)
        return [parse_lot(raw) for raw in data or []]

    async def async_validate(self) -> None:
        """Make one cheap call that fails if the key is wrong."""
        await self._get("order/list", {"limit": "1"})
