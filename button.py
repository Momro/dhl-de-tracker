from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity_helpers import track_shipment_entities
from .sensor import DHLParcelEntity


class DHLMailPollButton(ButtonEntity):
    def __init__(self, coordinator, entry):
        self.coordinator = coordinator
        self._entry_id = entry.entry_id
        self._entry_title = entry.title

    @property
    def unique_id(self):
        return f"{self._entry_id}_mail_poll"

    @property
    def name(self):
        return "Mails jetzt prüfen"

    @property
    def icon(self):
        return "mdi:email-sync"

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._entry_id)},
            "name": self._entry_title or "DHL Tracking",
            "manufacturer": "DHL",
        }

    async def async_press(self) -> None:
        await self.coordinator.async_manual_poll()


class DHLDeleteButton(DHLParcelEntity, ButtonEntity):
    """Delete parcel button."""

    @property
    def unique_id(self):
        return f"{self._entry_id}_{self.shipment_number}_delete"

    @property
    def name(self):
        return f"Paket löschen {self.shipment_number}"

    @property
    def icon(self):
        return "mdi:delete"

    async def async_press(self) -> None:
        """Handle the button press."""
        await self.coordinator.async_delete_parcel(self.shipment_number)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the button platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.imap_configured:
        async_add_entities([DHLMailPollButton(coordinator, entry)])

    track_shipment_entities(
        coordinator,
        entry,
        async_add_entities,
        lambda coordinator, number: [DHLDeleteButton(coordinator, number, entry.entry_id)],
    )
