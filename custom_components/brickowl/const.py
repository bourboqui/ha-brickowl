"""Constants for the Brick Owl integration.

Marketplace-specific values live here and in marketplace.py; every other
module under custom_components/ is identical to its ha-bricklink twin.
"""

from __future__ import annotations

from typing import Final

from .api import ORDER_STATUSES as API_ORDER_STATUSES

DOMAIN: Final = "brickowl"
MARKETPLACE_NAME: Final = "Brick Owl"
ATTRIBUTION: Final = "Data provided by Brick Owl (https://www.brickowl.com)"

# Credentials stored in the config entry, in form order. All are masked in
# the forms and redacted from diagnostics.
CREDENTIAL_FIELDS: Final[tuple[str, ...]] = ("api_key",)
# Non-secret fields asked for before the credentials, shown as plain text and
# pre-filled on reauth. Entries missing one are sent to reauth. Brick Owl
# requires every request's User-Agent to match the name given to the API key.
IDENTITY_FIELDS: Final[tuple[str, ...]] = ("key_name",)
# Where users get their credentials; linked from the setup form.
CREDENTIALS_URL: Final = "https://www.brickowl.com/api_docs"
# Brick Owl keys are not tied to an IP address.
SHOW_PUBLIC_IP: Final = False

# Which credential identifies the account. Hashed into the config entry's
# unique ID, which only detects duplicate setups; entities use the entry ID.
ACCOUNT_ID_FIELD: Final = "api_key"

# Options (identical keys in both integrations).
CONF_ORDERS_INTERVAL: Final = "orders_interval"
CONF_INVENTORY_INTERVAL: Final = "inventory_interval"
CONF_FETCH_INBOUND: Final = "fetch_inbound"
CONF_OPEN_STATUSES: Final = "open_statuses"
CONF_TO_PICK_STATUSES: Final = "to_pick_statuses"
CONF_TO_SHIP_STATUSES: Final = "to_ship_statuses"
CONF_INBOUND_STATUSES: Final = "inbound_statuses"

# Poll intervals in minutes.
DEFAULT_ORDERS_INTERVAL: Final = 10
MIN_ORDERS_INTERVAL: Final = 5
DEFAULT_INVENTORY_INTERVAL: Final = 60
MIN_INVENTORY_INTERVAL: Final = 30
MAX_INTERVAL: Final = 1440

ORDER_STATUSES: Final[tuple[str, ...]] = API_ORDER_STATUSES

# Default status mapping.
DEFAULT_OPEN_STATUSES: Final[tuple[str, ...]] = (
    "Pending",
    "Payment Submitted",
    "Payment Received",
    "Processing",
    "Processed",
    "On Hold",
)
DEFAULT_TO_PICK_STATUSES: Final[tuple[str, ...]] = ("Payment Received",)
DEFAULT_TO_SHIP_STATUSES: Final[tuple[str, ...]] = ("Processing", "Processed")
# Orders I placed as a buyer that have not shipped yet. "Shipped" is left out
# because Brick Owl has no "filed" flag, so it would return every past purchase.
DEFAULT_INBOUND_STATUSES: Final[tuple[str, ...]] = (
    "Pending",
    "Payment Submitted",
    "Payment Received",
    "Processing",
    "Processed",
    "On Hold",
)
