from typing import Any, Dict
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DHLTrackingDataUpdateCoordinator
from .entity_helpers import track_shipment_entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the sensor platform."""
    coordinator: DHLTrackingDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    track_shipment_entities(
        coordinator,
        entry,
        async_add_entities,
        lambda coordinator, number: [
            DHLStatusSensor(coordinator, number, entry.entry_id),
            DHLLastEventSensor(coordinator, number, entry.entry_id),
        ],
    )


def _location_of(event: Dict[str, Any]) -> str:
    addr = (event.get("location", {}) or {}).get("address", {}) or {}
    return addr.get("addressLocality") or ""


class DHLParcelEntity(CoordinatorEntity):
    """Base class for DHL parcel entities."""

    def __init__(self, coordinator, shipment_number, entry_id):
        """Initialize."""
        super().__init__(coordinator)
        self.shipment_number = shipment_number
        self._entry_id = entry_id

    @property
    def parcel_data(self):
        """Return parcel data."""
        return (self.coordinator.data or {}).get(self.shipment_number, {})

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, f"{self._entry_id}_{self.shipment_number}")},
            "name": f"DHL {self.shipment_number}",
            "manufacturer": "DHL",
            "model": self.parcel_data.get("service") or "Sendung",
        }


class DHLStatusSensor(DHLParcelEntity, SensorEntity):
    """Aktueller Sendungsstatus (description der Unified API, deutsch)."""

    @property
    def unique_id(self):
        return f"{self._entry_id}_{self.shipment_number}_status"

    @property
    def name(self):
        return f"DHL Status {self.shipment_number}"

    @property
    def icon(self):
        return "mdi:package-variant"

    @property
    def native_value(self):
        st = self.parcel_data.get("status", {})
        return st.get("description") or st.get("status") or "unbekannt"

    @property
    def extra_state_attributes(self):
        st = self.parcel_data.get("status", {})
        details = self.parcel_data.get("details", {}) or {}
        events = self.parcel_data.get("events", [])[:10]
        return {
            "shipment_number": self.shipment_number,
            "service": self.parcel_data.get("service"),
            "status_code": st.get("statusCode"),
            "status_detailed": st.get("statusDetailed"),
            "timestamp": st.get("timestamp"),
            "location": _location_of(st),
            "product": (details.get("product", {}) or {}).get("productName"),
            "weight_kg": (details.get("weight", {}) or {}).get("value"),
            "pieces": details.get("totalNumberOfPieces"),
            "service_url": self.parcel_data.get("serviceUrl"),
            "events": [
                {
                    "timestamp": e.get("timestamp"),
                    "status_code": e.get("statusCode"),
                    "description": e.get("description"),
                    "location": _location_of(e),
                }
                for e in events
            ],
        }


class DHLLastEventSensor(DHLParcelEntity, SensorEntity):
    """Neuester Tracking-Event (events[0] ist der aktuellste)."""

    @property
    def unique_id(self):
        return f"{self._entry_id}_{self.shipment_number}_last_event"

    @property
    def name(self):
        return f"DHL letzter Scan {self.shipment_number}"

    @property
    def icon(self):
        return "mdi:map-marker-path"

    @property
    def native_value(self):
        events = self.parcel_data.get("events", [])
        return events[0].get("timestamp") if events else None

    @property
    def extra_state_attributes(self):
        events = self.parcel_data.get("events", [])
        if not events:
            return {}
        e = events[0]
        return {
            "description": e.get("description"),
            "status_code": e.get("statusCode"),
            "location": _location_of(e),
        }
