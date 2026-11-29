"""HA-free Brick Owl API client. Do not import homeassistant in this package."""

from .client import ORDER_STATUSES, BrickOwlClient
from .errors import (
    MarketplaceAuthError,
    MarketplaceConnectionError,
    MarketplaceError,
    MarketplaceNotSupportedError,
    MarketplaceRateLimitError,
)
from .models import Lot, Order
from .summary import (
    InventorySummary,
    OrderGroup,
    OrdersSummary,
    summarize_inventory,
    summarize_orders,
)

Client = BrickOwlClient

__all__ = [
    "ORDER_STATUSES",
    "BrickOwlClient",
    "Client",
    "InventorySummary",
    "Lot",
    "MarketplaceAuthError",
    "MarketplaceConnectionError",
    "MarketplaceError",
    "MarketplaceNotSupportedError",
    "MarketplaceRateLimitError",
    "Order",
    "OrderGroup",
    "OrdersSummary",
    "summarize_inventory",
    "summarize_orders",
]
