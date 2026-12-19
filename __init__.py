from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import DHLTrackingApi
from .const import (
    DOMAIN,
    LOGGER,
    CONF_API_KEY,
    CONF_TRACKING_FILE,
    CONF_TRACKING_NUMBERS,
    DEFAULT_TRACKING_FILE,
    CONF_IMAP_HOST,
    CONF_ALLOWED_SENDERS,
    DEFAULT_ALLOWED_SENDERS,
    IMAP_CONF_KEYS,
)
from .coordinator import DHLTrackingDataUpdateCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the DHL Tracking component."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up DHL Tracking from a config entry."""
    session = async_get_clientsession(hass)
    api = DHLTrackingApi(entry.data[CONF_API_KEY], session)
    imap_cfg = {k: entry.data[k] for k in IMAP_CONF_KEYS if entry.data.get(k)}
    if not imap_cfg.get(CONF_IMAP_HOST):
        imap_cfg = None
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
    )

    # Ein fehlgeschlagener erster Refresh soll das Setup nicht blockieren
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:
        LOGGER.warning("Erstes DHL-Update fehlgeschlagen, Retry später: %s", err)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """v1 (OAuth-Scraping) -> v2 (Unified API) -> v3 (+ optionaler IMAP-Scan)."""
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
    return True
