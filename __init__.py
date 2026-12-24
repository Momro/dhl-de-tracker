import hashlib

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .api import DHLTrackingApi, DHLTrackingApiRateLimiter
from .const import (
    DOMAIN,
    LOGGER,
    CONF_API_KEY,
    CONF_TRACKING_FILE,
    CONF_TRACKING_NUMBERS,
    CONF_RECIPIENT_POSTAL_CODE,
    DEFAULT_TRACKING_FILE,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_IMAP_USER,
    CONF_IMAP_PASS,
    CONF_IMAP_MAILBOX,
    DEFAULT_IMAP_PORT,
    DEFAULT_IMAP_MAILBOX,
    CONF_MAIL_SCAN_INTERVAL,
    CONF_MAIL_SCAN_ENABLED,
    DEFAULT_MAIL_SCAN_ENABLED,
    DEFAULT_MAIL_SCAN_INTERVAL,
    CONF_ALLOWED_SENDERS,
    DEFAULT_ALLOWED_SENDERS,
    API_RATE_LIMITERS_KEY,
)
from .coordinator import DHLTrackingDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
]


def _get_rate_limiter(hass: HomeAssistant, api_key: str) -> DHLTrackingApiRateLimiter:
    digest = hashlib.sha256(api_key.encode()).hexdigest()
    limiters = hass.data.setdefault(API_RATE_LIMITERS_KEY, {})
    if digest not in limiters:
        limiters[digest] = DHLTrackingApiRateLimiter(hass, digest)
    return limiters[digest]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the DHL Tracking component."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up DHL Tracking from a config entry."""
    session = async_get_clientsession(hass)
    api_key = entry.data[CONF_API_KEY]
    api = DHLTrackingApi(
        api_key,
        session,
        rate_limiter=_get_rate_limiter(hass, api_key),
    )
    imap_cfg = None
    if entry.data.get(CONF_IMAP_HOST):
        imap_cfg = {
            "IMAP_HOST": entry.data[CONF_IMAP_HOST],
            "IMAP_PORT": entry.data.get(CONF_IMAP_PORT) or DEFAULT_IMAP_PORT,
            "MAIL_USER": entry.data.get(CONF_IMAP_USER) or "",
            "MAIL_PASS": entry.data.get(CONF_IMAP_PASS) or "",
            "MAILBOX": entry.data.get(CONF_IMAP_MAILBOX) or DEFAULT_IMAP_MAILBOX,
        }
    allowed = [
        s.strip()
        for s in (entry.data.get(CONF_ALLOWED_SENDERS) or DEFAULT_ALLOWED_SENDERS).split(",")
        if s.strip()
    ]
    coordinator = DHLTrackingDataUpdateCoordinator(
        hass,
        api,
        entry.data.get(CONF_TRACKING_FILE, DEFAULT_TRACKING_FILE),
        tracking_numbers=entry.data.get(CONF_TRACKING_NUMBERS, []),
        imap_cfg=imap_cfg,
        allowed_senders=allowed,
        mail_scan_interval=entry.data.get(
            CONF_MAIL_SCAN_INTERVAL, DEFAULT_MAIL_SCAN_INTERVAL
        ),
        mail_scan_enabled=entry.data.get(
            CONF_MAIL_SCAN_ENABLED, DEFAULT_MAIL_SCAN_ENABLED
        ),
        entry=entry,
    )

    try:
        await coordinator.async_scan_mailbox()
    except Exception as err:
        LOGGER.warning("Initiale Mailbox-Prüfung fehlgeschlagen: %s", err)

    # Ein fehlgeschlagener erster Refresh soll das Setup nicht blockieren
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:
        LOGGER.warning("Erstes DHL-Update fehlgeschlagen, Retry später: %s", err)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if imap_cfg:
        entry.async_on_unload(
            async_track_time_interval(
                hass,
                coordinator.async_scheduled_mail_poll,
                coordinator.mail_scan_interval,
            )
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


def _remove_legacy_party_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.endswith(("_sender", "_receiver")):
            registry.async_remove(entity.entity_id)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migriert historische Config-Entries auf die aktuelle Version."""
    if entry.version == 1:
        data = {
            k: v for k, v in entry.data.items() if k in (CONF_API_KEY, CONF_TRACKING_FILE)
        }
        hass.config_entries.async_update_entry(entry, data=data, version=2)
        LOGGER.info("DHL Config Entry auf v2 (Unified API) migriert")
    if entry.version == 2:
        # v3 ergänzt optionale IMAP-Felder — Daten bleiben, Felder defaulten leer
        hass.config_entries.async_update_entry(entry, version=3)
        LOGGER.info("DHL Config Entry auf v3 (IMAP-Scan optional) migriert")
    if entry.version == 3:
        # v4 ergänzt die Absender-Allowlist — Default: nur @dhl.de
        data = dict(entry.data)
        data.setdefault(CONF_ALLOWED_SENDERS, DEFAULT_ALLOWED_SENDERS)
        hass.config_entries.async_update_entry(entry, data=data, version=4)
        LOGGER.info("DHL Config Entry auf v4 (Absender-Allowlist) migriert")
    if entry.version == 4:
        data = dict(entry.data)
        data.pop(CONF_RECIPIENT_POSTAL_CODE, None)
        hass.config_entries.async_update_entry(entry, data=data, version=5)
        _remove_legacy_party_entities(hass, entry)
        LOGGER.info("DHL Config Entry auf v5 (nicht unterstützte Partei-Daten entfernt) migriert")
    return True
