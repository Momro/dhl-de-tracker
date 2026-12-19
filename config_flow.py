from typing import Any, Dict
import voluptuous as vol

from homeassistant import config_entries
from .const import (
    DOMAIN,
    CONF_API_KEY,
    CONF_TRACKING_FILE,
    DEFAULT_TRACKING_FILE,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_IMAP_USER,
    CONF_IMAP_PASS,
    CONF_IMAP_MAILBOX,
    DEFAULT_IMAP_PORT,
    DEFAULT_IMAP_MAILBOX,
    CONF_ALLOWED_SENDERS,
    DEFAULT_ALLOWED_SENDERS,
)


class DHLTrackingConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config Flow v3: DHL API-Key + optional IMAP-Postfach-Scan + Tracking-Datei.

    Kein OAuth — die Shipment Tracking - Unified API authentisiert nur per
    'DHL-API-Key'-Header. Das IMAP-Postfach wird (falls konfiguriert) direkt
    von der Integration zyklisch nach neuen DHL-Mails durchsucht; gefundene
    Sendungsnummern landen in der Tracking-Datei.
    """

    VERSION = 4

    async def async_step_user(self, user_input: Dict[str, Any] = None) -> Dict[str, Any]:
        errors: Dict[str, str] = {}
        if user_input is not None:
            imap_host = (user_input.get(CONF_IMAP_HOST) or "").strip()
            imap_user = (user_input.get(CONF_IMAP_USER) or "").strip()
            imap_pass = user_input.get(CONF_IMAP_PASS) or ""
            if imap_host and not (imap_user and imap_pass):
                errors["base"] = "imap_incomplete"
            else:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                data = {
                    CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                    CONF_TRACKING_FILE: user_input.get(CONF_TRACKING_FILE) or DEFAULT_TRACKING_FILE,
                    CONF_ALLOWED_SENDERS: (user_input.get(CONF_ALLOWED_SENDERS) or DEFAULT_ALLOWED_SENDERS).strip(),
                }
                if imap_host:
                    data.update({
                        CONF_IMAP_HOST: imap_host,
                        CONF_IMAP_PORT: int(user_input.get(CONF_IMAP_PORT) or DEFAULT_IMAP_PORT),
                        CONF_IMAP_USER: imap_user,
                        CONF_IMAP_PASS: imap_pass,
                        CONF_IMAP_MAILBOX: (user_input.get(CONF_IMAP_MAILBOX) or DEFAULT_IMAP_MAILBOX).strip(),
                    })
                return self.async_create_entry(title="DHL Tracking", data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_API_KEY): str,
                vol.Optional(CONF_TRACKING_FILE, default=DEFAULT_TRACKING_FILE): str,
                vol.Optional(CONF_ALLOWED_SENDERS, default=DEFAULT_ALLOWED_SENDERS): str,
                vol.Optional(CONF_IMAP_HOST): str,
                vol.Optional(CONF_IMAP_PORT, default=DEFAULT_IMAP_PORT): int,
                vol.Optional(CONF_IMAP_USER): str,
                vol.Optional(CONF_IMAP_PASS): str,
                vol.Optional(CONF_IMAP_MAILBOX, default=DEFAULT_IMAP_MAILBOX): str,
            }),
            errors=errors,
        )
