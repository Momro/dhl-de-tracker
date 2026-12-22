from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity_helpers import track_shipment_entities
from .sensor import DHLEntryEntity, DHLParcelEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensor platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    entry_entities = [DHLApiPollStatusSensor(coordinator, entry)]
    if coordinator.imap_configured:
        entry_entities.append(DHLMailScanStatusSensor(coordinator, entry))
    async_add_entities(entry_entities)

    track_shipment_entities(
        coordinator,
        entry,
        async_add_entities,
        lambda coordinator, number: [DHLLiveTrackingSensor(coordinator, number, entry.entry_id)],
    )


class DHLMailScanStatusSensor(DHLEntryEntity, BinarySensorEntity):
    """AN, wenn der letzte Mailabruf erfolgreich war; unbekannt vor dem ersten Scan."""

    @property
    def unique_id(self):
        return f"{self._entry_id}_mail_scan_success"

    @property
    def name(self):
        return "DHL Mailabruf erfolgreich"

    @property
    def icon(self):
        if not self.coordinator.mail_scan_enabled:
            return "mdi:email-off"
        if self.is_on is None:
            return "mdi:email-sync"
        return "mdi:email-check" if self.is_on else "mdi:email-alert"

    @property
    def is_on(self):
        if not self.coordinator.mail_scan_enabled:
            return None
        return self.coordinator.last_mail_scan_success

    @property
    def extra_state_attributes(self):
        enabled = self.coordinator.mail_scan_enabled
        if not enabled:
            status = "disabled"
        elif self.is_on is None:
            status = "unknown"
        else:
            status = "success" if self.is_on else "error"
        return {
            "automatic_enabled": enabled,
            "status": status,
            "last_success": self.coordinator.last_mail_scan_success,
        }


class DHLApiPollStatusSensor(DHLEntryEntity, BinarySensorEntity):
    """AN, wenn das letzte Polling der DHL API erfolgreich war."""

    @property
    def unique_id(self):
        return f"{self._entry_id}_api_poll_success"

    @property
    def name(self):
        return "DHL API-Abfrage erfolgreich"

    @property
    def icon(self):
        if self.coordinator.api_poll_idle:
            return "mdi:sleep"
        if self.is_on is None:
            return "mdi:api"
        return "mdi:check-circle" if self.is_on else "mdi:alert-circle"

    @property
    def is_on(self):
        if self.coordinator.api_poll_idle:
            return None
        return self.coordinator.last_api_poll_success

    @property
    def extra_state_attributes(self):
        if self.coordinator.api_poll_idle:
            status = "idle"
        elif self.is_on is None:
            status = "unknown"
        else:
            status = "success" if self.is_on else "error"
        return {"status": status}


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
