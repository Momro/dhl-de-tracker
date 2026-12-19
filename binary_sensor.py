from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .sensor import DHLParcelEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensor platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    entities = []
    for shipment_number in coordinator.data:
        entities.append(DHLLiveTrackingSensor(coordinator, shipment_number))

    async_add_entities(entities)


class DHLLiveTrackingSensor(DHLParcelEntity, BinarySensorEntity):
    """AN, solange eine Sendung in Zustellung ist (Zustellfahrzeug / out-for-delivery)."""

    @property
    def unique_id(self):
        return f"{self.shipment_number}_live"

    @property
    def name(self):
        return f"DHL in Zustellung {self.shipment_number}"

    @property
    def icon(self):
        return "mdi:truck-delivery"

    @property
    def is_on(self):
        return self.coordinator.is_in_delivery(self.shipment_number)

    @property
    def extra_state_attributes(self):
        st = self.parcel_data.get("status", {})
        return {
            "status_code": st.get("statusCode"),
            "description": st.get("description"),
            "timestamp": st.get("timestamp"),
        }
