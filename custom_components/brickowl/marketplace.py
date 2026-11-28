"""Glue between Home Assistant and the Brick Owl API client.

This is one of the few modules that differs from ha-bricklink.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
from typing import Any

import aiohttp

from .api import BrickOwlClient
from .const import ACCOUNT_ID_FIELD


def create_client(
    session: aiohttp.ClientSession, data: Mapping[str, Any]
) -> BrickOwlClient:
    """Build an API client from config entry data."""
    return BrickOwlClient(session, api_key=data["api_key"])


def account_unique_id(data: Mapping[str, Any]) -> str:
    """Return a stable, non-reversible ID for the account."""
    return hashlib.sha256(str(data[ACCOUNT_ID_FIELD]).encode()).hexdigest()[:16]
