from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .sensor import DHLEntryEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.imap_configured:
        async_add_entities([DHLMailScanSwitch(coordinator, entry)])


class DHLMailScanSwitch(DHLEntryEntity, SwitchEntity):
    @property
    def unique_id(self):
        return f"{self._entry_id}_mail_scan_enabled"

    @property
    def name(self):
        return "DHL Automatischer Mailabruf"

    @property
    def icon(self):
        return "mdi:email-sync" if self.is_on else "mdi:email-off"

    @property
    def is_on(self):
        return self.coordinator.mail_scan_enabled

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_mail_scan_enabled(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_mail_scan_enabled(False)
