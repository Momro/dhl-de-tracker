from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .sensor import DHLParcelEntity

async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the button platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    entities = []
    for shipment_number in coordinator.data:
        entities.append(DHLDeleteButton(coordinator, shipment_number))
    
    async_add_entities(entities)

class DHLDeleteButton(DHLParcelEntity, ButtonEntity):
    """Delete parcel button."""

    @property
    def unique_id(self):
        return f"{self.shipment_number}_delete"

    @property
    def name(self):
        return f"Paket löschen {self.shipment_number}"

    @property
    def icon(self):
        return "mdi:delete"

    async def async_press(self) -> None:
        """Handle the button press."""
        await self.coordinator.async_delete_parcel(self.shipment_number)
