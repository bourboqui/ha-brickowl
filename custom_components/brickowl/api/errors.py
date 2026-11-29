"""Errors raised by the marketplace API clients.

This module must stay identical in ha-bricklink and ha-brickowl.
"""

from __future__ import annotations


class MarketplaceError(Exception):
    """Base error for marketplace API failures."""


class MarketplaceAuthError(MarketplaceError):
    """Credentials were rejected."""


class MarketplaceRateLimitError(MarketplaceError):
    """The marketplace rate limit was hit."""


class MarketplaceConnectionError(MarketplaceError):
    """The marketplace could not be reached or returned garbage."""


class MarketplaceNotSupportedError(MarketplaceError):
    """The endpoint does not exist or is not available for this account."""
