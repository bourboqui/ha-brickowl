"""Config and options flows. Identical in ha-bricklink and ha-brickowl."""

from __future__ import annotations

from collections.abc import Mapping
import ipaddress
import logging
from typing import Any

import aiohttp
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import probatio as vol

from .api import MarketplaceAuthError, MarketplaceError
from .const import (
    CONF_FETCH_INBOUND,
    CONF_INBOUND_STATUSES,
    CONF_INVENTORY_INTERVAL,
    CONF_OPEN_STATUSES,
    CONF_ORDERS_INTERVAL,
    CONF_TO_PICK_STATUSES,
    CONF_TO_SHIP_STATUSES,
    CREDENTIAL_FIELDS,
    CREDENTIALS_URL,
    DEFAULT_INBOUND_STATUSES,
    DEFAULT_INVENTORY_INTERVAL,
    DEFAULT_OPEN_STATUSES,
    DEFAULT_ORDERS_INTERVAL,
    DEFAULT_TO_PICK_STATUSES,
    DEFAULT_TO_SHIP_STATUSES,
    DOMAIN,
    IDENTITY_FIELDS,
    MARKETPLACE_NAME,
    MAX_INTERVAL,
    MIN_INVENTORY_INTERVAL,
    MIN_ORDERS_INTERVAL,
    ORDER_STATUSES,
    SHOW_PUBLIC_IP,
)
from .marketplace import account_unique_id, create_client

_LOGGER = logging.getLogger(__name__)

# Returns the caller's public IPv4 address as plain text.
PUBLIC_IP_URL = "https://api.ipify.org"
PUBLIC_IP_TIMEOUT = aiohttp.ClientTimeout(total=5)
PUBLIC_IP_UNKNOWN = "not found (look it up on your router or a what-is-my-IP site)"


async def async_lookup_public_ip(session: aiohttp.ClientSession) -> str | None:
    """Return the public IPv4 address requests leave from, or None."""
    try:
        async with session.get(PUBLIC_IP_URL, timeout=PUBLIC_IP_TIMEOUT) as resp:
            resp.raise_for_status()
            text = (await resp.text()).strip()
        return str(ipaddress.IPv4Address(text))
    except Exception as err:
        _LOGGER.debug("Could not look up the public IP address: %s", err)
        return None


async def _async_public_ip(hass: HomeAssistant) -> str | None:
    return await async_lookup_public_ip(async_get_clientsession(hass))


def _credentials_schema(defaults: Mapping[str, Any] | None = None) -> vol.Schema:
    """Identity fields in plain text, then every credential masked.

    Identity fields (such as Brick Owl's key name) are pre-filled from
    `defaults`; credentials never are.
    """
    defaults = defaults or {}
    text = TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT))
    password = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
    fields: dict[Any, Any] = {}
    for key in IDENTITY_FIELDS:
        if default := defaults.get(key):
            fields[vol.Required(key, default=default)] = text
        else:
            fields[vol.Required(key)] = text
    for key in CREDENTIAL_FIELDS:
        fields[vol.Required(key)] = password
    return vol.Schema(fields)


def _clean(user_input: Mapping[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """Strip whitespace; return the cleaned input and errors for empty fields."""
    cleaned = {k: str(v).strip() for k, v in user_input.items()}
    errors = {k: "required" for k in IDENTITY_FIELDS if not cleaned.get(k)}
    return cleaned, errors


async def _validate(flow: ConfigFlow, data: Mapping[str, Any]) -> dict[str, str]:
    """Try the credentials; return form errors (empty when they work)."""
    client = create_client(async_get_clientsession(flow.hass), data)
    try:
        await client.async_validate()
    except MarketplaceAuthError:
        return {"base": "invalid_auth"}
    except MarketplaceError:
        return {"base": "cannot_connect"}
    except Exception:
        _LOGGER.exception(
            "Unexpected error validating %s credentials", MARKETPLACE_NAME
        )
        return {"base": "unknown"}
    return {}


class MarketplaceConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup and reauth flows."""

    VERSION = 1
    # 1.2: entity and device IDs use the entry ID (see async_migrate_entry).
    MINOR_VERSION = 2
    _placeholders: dict[str, str] | None = None

    async def _description_placeholders(self) -> dict[str, str]:
        """Link to the credentials page and, if useful, the public IP.

        The IP lookup runs once per flow, not on every redisplay of the form.
        """
        if self._placeholders is None:
            ip = await _async_public_ip(self.hass) if SHOW_PUBLIC_IP else None
            self._placeholders = {
                "credentials_url": CREDENTIALS_URL,
                "public_ip": ip or PUBLIC_IP_UNKNOWN,
            }
        return self._placeholders

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input, errors = _clean(user_input)
            await self.async_set_unique_id(account_unique_id(user_input))
            self._abort_if_unique_id_configured()
            errors = errors or await _validate(self, user_input)
            if not errors:
                return self.async_create_entry(
                    title=f"{MARKETPLACE_NAME} store", data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_credentials_schema(user_input),
            errors=errors,
            description_placeholders=await self._description_placeholders(),
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauth when the marketplace rejects the stored credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for new credentials for the same account."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input, errors = _clean(user_input)
            errors = errors or await _validate(self, user_input)
            if not errors:
                # New credentials usually mean a regenerated key or token,
                # which changes the hashed ID, so move the ID along with them.
                # Entities and the device are keyed on the entry ID, so they
                # keep their history, names and areas.
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=account_unique_id(user_input),
                    data=user_input,
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_credentials_schema(user_input or entry.data),
            errors=errors,
            description_placeholders=await self._description_placeholders(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MarketplaceOptionsFlow:
        """Return the options flow."""
        return MarketplaceOptionsFlow()


def _status_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(ORDER_STATUSES),
            multiple=True,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _minutes_selector(minimum: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum,
            max=MAX_INTERVAL,
            step=1,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement="min",
        )
    )


class MarketplaceOptionsFlow(OptionsFlowWithReload):
    """Poll intervals and the status mapping."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options; the entry reloads on save."""
        if user_input is not None:
            user_input[CONF_ORDERS_INTERVAL] = int(user_input[CONF_ORDERS_INTERVAL])
            user_input[CONF_INVENTORY_INTERVAL] = int(
                user_input[CONF_INVENTORY_INTERVAL]
            )
            return self.async_create_entry(data=user_input)

        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ORDERS_INTERVAL,
                    default=opts.get(CONF_ORDERS_INTERVAL, DEFAULT_ORDERS_INTERVAL),
                ): _minutes_selector(MIN_ORDERS_INTERVAL),
                vol.Required(
                    CONF_INVENTORY_INTERVAL,
                    default=opts.get(
                        CONF_INVENTORY_INTERVAL, DEFAULT_INVENTORY_INTERVAL
                    ),
                ): _minutes_selector(MIN_INVENTORY_INTERVAL),
                vol.Required(
                    CONF_OPEN_STATUSES,
                    default=list(opts.get(CONF_OPEN_STATUSES, DEFAULT_OPEN_STATUSES)),
                ): _status_selector(),
                vol.Required(
                    CONF_TO_PICK_STATUSES,
                    default=list(
                        opts.get(CONF_TO_PICK_STATUSES, DEFAULT_TO_PICK_STATUSES)
                    ),
                ): _status_selector(),
                vol.Required(
                    CONF_TO_SHIP_STATUSES,
                    default=list(
                        opts.get(CONF_TO_SHIP_STATUSES, DEFAULT_TO_SHIP_STATUSES)
                    ),
                ): _status_selector(),
                vol.Required(
                    CONF_FETCH_INBOUND,
                    default=opts.get(CONF_FETCH_INBOUND, True),
                ): BooleanSelector(),
                vol.Required(
                    CONF_INBOUND_STATUSES,
                    default=list(
                        opts.get(CONF_INBOUND_STATUSES, DEFAULT_INBOUND_STATUSES)
                    ),
                ): _status_selector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
