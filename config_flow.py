from typing import Any, Dict, Optional

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    DOMAIN,
    CONF_API_KEY,
    CONF_TRACKING_FILE,
    CONF_TRACKING_NUMBERS,
    DEFAULT_TRACKING_FILE,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_IMAP_USER,
    CONF_IMAP_PASS,
    CONF_IMAP_MAILBOX,
    CONF_MAIL_SCAN_INTERVAL,
    DEFAULT_IMAP_PORT,
    DEFAULT_IMAP_MAILBOX,
    DEFAULT_MAIL_SCAN_INTERVAL,
    CONF_ALLOWED_SENDERS,
    DEFAULT_ALLOWED_SENDERS,
)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _tracking_numbers(value: Any) -> list[str]:
    return list(dict.fromkeys(
        number for number in (_text(item) for item in str(value or "").split(",")) if number
    ))


def _mail_scan_interval(user_input: Dict[str, Any], existing: Dict[str, Any]) -> Any:
    value = user_input.get(CONF_MAIL_SCAN_INTERVAL)
    if value is None or value == "":
        value = existing.get(CONF_MAIL_SCAN_INTERVAL, DEFAULT_MAIL_SCAN_INTERVAL)
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


def _config_schema(current: Optional[Dict[str, Any]] = None) -> vol.Schema:
    existing = current or {}
    api_key_field = (
        vol.Optional(CONF_API_KEY)
        if current is not None
        else vol.Required(CONF_API_KEY)
    )
    return vol.Schema({
        api_key_field: str,
        vol.Optional(
            CONF_TRACKING_FILE,
            default=existing.get(CONF_TRACKING_FILE, DEFAULT_TRACKING_FILE),
        ): str,
        vol.Optional(
            CONF_TRACKING_NUMBERS,
            default=", ".join(existing.get(CONF_TRACKING_NUMBERS, [])),
        ): str,
        vol.Optional(
            CONF_ALLOWED_SENDERS,
            default=existing.get(CONF_ALLOWED_SENDERS, DEFAULT_ALLOWED_SENDERS),
        ): str,
        vol.Optional(CONF_IMAP_HOST, default=existing.get(CONF_IMAP_HOST, "")): str,
        vol.Optional(
            CONF_IMAP_PORT,
            default=existing.get(CONF_IMAP_PORT, DEFAULT_IMAP_PORT),
        ): int,
        vol.Optional(CONF_IMAP_USER, default=existing.get(CONF_IMAP_USER, "")): str,
        vol.Optional(CONF_IMAP_PASS): str,
        vol.Optional(
            CONF_IMAP_MAILBOX,
            default=existing.get(CONF_IMAP_MAILBOX, DEFAULT_IMAP_MAILBOX),
        ): str,
        vol.Optional(
            CONF_MAIL_SCAN_INTERVAL,
            default=existing.get(CONF_MAIL_SCAN_INTERVAL, DEFAULT_MAIL_SCAN_INTERVAL),
        ): vol.All(vol.Coerce(int), vol.Range(min=1)),
    })


def _data_from_input(
    user_input: Dict[str, Any], current: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    existing = current or {}
    data = {
        CONF_API_KEY: _text(user_input.get(CONF_API_KEY)) or _text(existing.get(CONF_API_KEY)),
        CONF_TRACKING_FILE: _text(user_input.get(CONF_TRACKING_FILE)) or DEFAULT_TRACKING_FILE,
        CONF_TRACKING_NUMBERS: _tracking_numbers(user_input.get(CONF_TRACKING_NUMBERS)),
        CONF_MAIL_SCAN_INTERVAL: _mail_scan_interval(user_input, existing),
        CONF_ALLOWED_SENDERS: _text(user_input.get(CONF_ALLOWED_SENDERS)) or DEFAULT_ALLOWED_SENDERS,
    }
    imap_host = _text(user_input.get(CONF_IMAP_HOST))
    if imap_host:
        data.update({
            CONF_IMAP_HOST: imap_host,
            CONF_IMAP_PORT: int(user_input.get(CONF_IMAP_PORT) or DEFAULT_IMAP_PORT),
            CONF_IMAP_USER: _text(user_input.get(CONF_IMAP_USER)),
            CONF_IMAP_PASS: str(user_input.get(CONF_IMAP_PASS) or "") or str(existing.get(CONF_IMAP_PASS) or ""),
            CONF_IMAP_MAILBOX: _text(user_input.get(CONF_IMAP_MAILBOX)) or DEFAULT_IMAP_MAILBOX,
        })
    return data


def _validation_error(data: Dict[str, Any]) -> Optional[str]:
    if not data[CONF_API_KEY]:
        return "api_key_required"
    interval = data.get(CONF_MAIL_SCAN_INTERVAL, DEFAULT_MAIL_SCAN_INTERVAL)
    if isinstance(interval, bool) or not isinstance(interval, int) or interval < 1:
        return "invalid_mail_scan_interval"
    if data.get(CONF_IMAP_HOST) and not (data.get(CONF_IMAP_USER) and data.get(CONF_IMAP_PASS)):
        return "imap_incomplete"
    return None


class DHLTrackingConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config Flow v4: API-Key, Sendungsnummern, Tracking-Datei und optionaler IMAP-Scan."""

    VERSION = 4

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DHLTrackingOptionsFlow(config_entry)

    async def async_step_user(self, user_input: Dict[str, Any] = None) -> Dict[str, Any]:
        errors = {}
        if user_input is not None:
            data = _data_from_input(user_input)
            error = _validation_error(data)
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="DHL Tracking", data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=_config_schema(),
            errors=errors,
        )


class DHLTrackingOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry):
        self._config_entry = config_entry

    async def async_step_init(self, user_input: Dict[str, Any] = None) -> Dict[str, Any]:
        errors = {}
        current = dict(self._config_entry.data)
        if user_input is not None:
            data = _data_from_input(user_input, current)
            error = _validation_error(data)
            if error:
                errors["base"] = error
            else:
                self.hass.config_entries.async_update_entry(self._config_entry, data=data)
                await self.hass.config_entries.async_reload(self._config_entry.entry_id)
                return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="init",
            data_schema=_config_schema(current),
            errors=errors,
        )
