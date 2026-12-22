from typing import Any, Dict
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, STATUS_DELIVERED
from .coordinator import DHLTrackingDataUpdateCoordinator
from .delivery_window import format_delivery_window, get_delivery_window
from .entity_helpers import track_shipment_entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the sensor platform."""
    coordinator: DHLTrackingDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entry_entities = [DHLLastApiPollSensor(coordinator, entry)]
    if coordinator.imap_configured:
        entry_entities.append(DHLLastMailScanSensor(coordinator, entry))
    async_add_entities(entry_entities)

    track_shipment_entities(
        coordinator,
        entry,
        async_add_entities,
        lambda coordinator, number: [
            DHLStatusSensor(coordinator, number, entry.entry_id),
            DHLLastEventSensor(coordinator, number, entry.entry_id),
            DHLSenderSensor(coordinator, number, entry.entry_id),
            DHLReceiverSensor(coordinator, number, entry.entry_id),
            DHLDeliveryWindowSensor(coordinator, number, entry.entry_id),
        ],
    )


def _location_of(event: Dict[str, Any]) -> str:
    addr = (event.get("location", {}) or {}).get("address", {}) or {}
    return addr.get("addressLocality") or ""


class DHLEntryEntity(CoordinatorEntity):
    """Basis für eintragsweite Status-Entitäten (Gerät des Config-Eintrags)."""

    def __init__(self, coordinator, entry):
        """Initialize."""
        super().__init__(coordinator)
        self._entry_id = entry.entry_id
        self._entry_title = entry.title

    @property
    def available(self):
        """Immer verfügbar, damit der Status auch bei fehlgeschlagenem Poll sichtbar bleibt."""
        return True

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._entry_id)},
            "name": self._entry_title or "DHL Tracking",
            "manufacturer": "DHL",
        }


class DHLLastMailScanSensor(DHLEntryEntity, SensorEntity):
    """Zeitpunkt des letzten IMAP-Mailabrufs (UTC)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def unique_id(self):
        return f"{self._entry_id}_last_mail_scan"

    @property
    def name(self):
        return "DHL Letzter Mailabruf"

    @property
    def icon(self):
        return "mdi:email-sync"

    @property
    def native_value(self):
        return self.coordinator.last_mail_scan


class DHLLastApiPollSensor(DHLEntryEntity, SensorEntity):
    """Zeitpunkt des letzten Pollings der DHL Tracking API (UTC)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def unique_id(self):
        return f"{self._entry_id}_last_api_poll"

    @property
    def name(self):
        return "DHL Letzte API-Abfrage"

    @property
    def icon(self):
        return "mdi:api"

    @property
    def native_value(self):
        return self.coordinator.last_api_poll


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


def _party_name(party: Dict[str, Any]) -> str | None:
    organization = party.get("organizationName")
    person = party.get("name") or " ".join(
        part for part in (party.get("givenName"), party.get("familyName")) if part
    )
    if organization and person and organization != person:
        return f"{organization} ({person})"
    return organization or person or None


class DHLPartySensor(DHLParcelEntity, SensorEntity):
    _role = ""
    _fallback_role = ""
    _label = ""
    _icon = ""

    @property
    def unique_id(self):
        return f"{self._entry_id}_{self.shipment_number}_{self._role}"

    @property
    def name(self):
        return f"DHL {self._label} {self.shipment_number}"

    @property
    def icon(self):
        return self._icon

    @property
    def party_data(self):
        details = self.parcel_data.get("details", {}) or {}
        return details.get(self._role) or details.get(self._fallback_role) or {}

    @property
    def native_value(self):
        return _party_name(self.party_data)

    @property
    def extra_state_attributes(self):
        party = self.party_data
        if not party:
            return {}
        address = party.get("address", {}) or {}
        return {
            "type": party.get("@type"),
            "name": party.get("name"),
            "organization_name": party.get("organizationName"),
            "given_name": party.get("givenName"),
            "family_name": party.get("familyName"),
            "street_address": address.get("streetAddress"),
            "address_line": address.get("addressLine"),
            "postal_code": address.get("postalCode"),
            "city": address.get("addressLocality"),
            "city_district": address.get("addressLocalityServicing"),
            "region": address.get("addressRegion"),
            "country_code": address.get("countryCode"),
        }


class DHLSenderSensor(DHLPartySensor):
    _role = "sender"
    _fallback_role = "shipper"
    _label = "Absender"
    _icon = "mdi:account-arrow-up"


class DHLReceiverSensor(DHLPartySensor):
    _role = "receiver"
    _fallback_role = "consignee"
    _label = "Empfänger"
    _icon = "mdi:account-arrow-down"


class DHLDeliveryWindowSensor(DHLParcelEntity, SensorEntity):
    @property
    def unique_id(self):
        return f"{self._entry_id}_{self.shipment_number}_delivery_window"

    @property
    def name(self):
        return f"DHL Lieferzeitfenster {self.shipment_number}"

    @property
    def icon(self):
        return "mdi:clock-outline"

    @property
    def native_value(self):
        return format_delivery_window(self.parcel_data)

    @property
    def extra_state_attributes(self):
        start, end = get_delivery_window(self.parcel_data)
        estimated = self.parcel_data.get("estimatedTimeOfDelivery")
        remark = self.parcel_data.get("estimatedTimeOfDeliveryRemark")
        if not any((start, end, estimated, remark)):
            return {}
        return {
            "estimated_from": start.isoformat() if start else None,
            "estimated_through": end.isoformat() if end else None,
            "estimated_time_of_delivery": estimated,
            "remark": remark,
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
        if (st.get("statusCode") or "").lower() == STATUS_DELIVERED:
            return "Zugestellt"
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
