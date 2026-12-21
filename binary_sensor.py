from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity_helpers import track_shipment_entities
from .sensor import DHLParcelEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensor platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    track_shipment_entities(
        coordinator,
        entry,
        async_add_entities,
        lambda coordinator, number: [DHLLiveTrackingSensor(coordinator, number, entry.entry_id)],
    )


class DHLLiveTrackingSensor(DHLParcelEntity, BinarySensorEntity):
    """AN, solange eine Sendung in Zustellung ist (Zustellfahrzeug / out-for-delivery)."""

    @property
    def unique_id(self):
        return f"{self._entry_id}_{self.shipment_number}_live"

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
