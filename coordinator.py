import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from functools import partial
from math import ceil
from typing import Any, Dict, List, Optional

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    LOGGER,
    UPDATE_INTERVAL_NORMAL,
    UPDATE_INTERVAL_DELIVERY,
    UPDATE_INTERVAL_DELIVERY_WINDOW,
    API_POLLING_DAILY_BUDGET,
    CONF_MAIL_SCAN_ENABLED,
    CONF_TRACKING_NUMBERS,
    DEFAULT_MAIL_SCAN_ENABLED,
    DEFAULT_MAIL_SCAN_INTERVAL,
    DELIVERED_RETENTION,
    STATUS_DELIVERED,
)
from .api import (
    DHLTrackingApi,
    DHLTrackingAuthError,
    DHLTrackingRateLimitError,
)
from .delivery_window import delivery_window_active
from .mailscan import fetch_new_shipments, merge_into_json


class DHLTrackingDataUpdateCoordinator(DataUpdateCoordinator):
    """Pollt die Unified Tracking API für manuelle Nummern und die Tracking-Datei.

    Optional (IMAP konfiguriert): scannt das DHL-Postfach im konfigurierten Intervall
    und mergedt neue Sendungsnummern in die Tracking-Datei (mailscan, im Executor).
    """

    def __init__(
        self,
        hass: HomeAssistant,
        api: DHLTrackingApi,
        tracking_file: str,
        tracking_numbers: Optional[List[str]] = None,
        imap_cfg: Optional[Dict[str, Any]] = None,
        allowed_senders: Optional[List[str]] = None,
        mail_scan_interval: int = DEFAULT_MAIL_SCAN_INTERVAL,
        mail_scan_enabled: bool = DEFAULT_MAIL_SCAN_ENABLED,
        entry=None,
    ):
        """Initialize."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL_NORMAL,
        )
        self.api = api
        self.tracking_file = tracking_file
        self._entry = entry
        self._tracking_numbers = tracking_numbers or []
        self._deleted_numbers: set[str] = set()
        self._imap_cfg = imap_cfg
        self._allowed_senders = allowed_senders
        self._mail_scan_interval = timedelta(minutes=mail_scan_interval)
        self._mail_scan_enabled = mail_scan_enabled
        self._mail_scan_lock = asyncio.Lock()
        self._last_mail_scan: Optional[datetime] = None
        self._last_mail_scan_success: Optional[bool] = None
        self._last_api_poll: Optional[datetime] = None
        self._last_api_poll_success: Optional[bool] = None
        self._api_poll_idle = True
        self._delivered_cleanup: Dict[str, datetime] = {}

    @property
    def imap_configured(self) -> bool:
        return self._imap_cfg is not None

    @property
    def mail_scan_interval(self) -> timedelta:
        return self._mail_scan_interval

    @property
    def mail_scan_enabled(self) -> bool:
        return self._mail_scan_enabled

    @property
    def last_mail_scan(self) -> Optional[datetime]:
        return self._last_mail_scan

    @property
    def last_mail_scan_success(self) -> Optional[bool]:
        return self._last_mail_scan_success

    @property
    def last_api_poll(self) -> Optional[datetime]:
        return self._last_api_poll

    @property
    def last_api_poll_success(self) -> Optional[bool]:
        return self._last_api_poll_success

    @property
    def api_poll_idle(self) -> bool:
        return self._api_poll_idle

    @property
    def deleted_numbers(self) -> set[str]:
        return self._deleted_numbers

    async def async_set_mail_scan_enabled(self, enabled: bool) -> None:
        if self._entry is not None:
            entry_data = dict(self._entry.data)
            entry_data[CONF_MAIL_SCAN_ENABLED] = enabled
            self.hass.config_entries.async_update_entry(
                self._entry, data=entry_data
            )
        self._mail_scan_enabled = enabled
        self.async_update_listeners()

    async def async_scan_mailbox(self, force: bool = False) -> int:
        if not self._imap_cfg:
            if force:
                raise HomeAssistantError("IMAP ist nicht konfiguriert.")
            return 0

        async with self._mail_scan_lock:
            if not self._mail_scan_enabled and not force:
                return 0
            now = datetime.now(timezone.utc)
            if (
                not force
                and self._last_mail_scan
                and now - self._last_mail_scan < self._mail_scan_interval
            ):
                return 0

            self._last_mail_scan = now
            try:
                found = await self.hass.async_add_executor_job(
                    partial(fetch_new_shipments, self._imap_cfg, True, self._allowed_senders)
                ) or []
                changed = 0
                if found:
                    changed = await self.hass.async_add_executor_job(
                        partial(merge_into_json, self.tracking_file, found)
                    )
            except Exception as err:
                self._last_mail_scan_success = False
                self.async_update_listeners()
                LOGGER.warning("Mailbox-Scan (IMAP) fehlgeschlagen: %s", err)
                if force:
                    raise HomeAssistantError(f"Mailbox-Scan fehlgeschlagen: {err}") from err
                return 0

            self._last_mail_scan_success = True
            self.async_update_listeners()
            LOGGER.info(
                "Mailbox-Scan: %d Sendungsnummern gefunden, %d geändert",
                len(found),
                changed,
            )
            return changed

    async def async_scheduled_mail_poll(self, _now=None) -> None:
        if not self._mail_scan_enabled:
            return
        try:
            changed = await self.async_scan_mailbox(force=True)
            if changed:
                await self.async_request_refresh()
        except Exception as err:
            LOGGER.warning("Geplanter Mailbox-Scan fehlgeschlagen: %s", err)

    async def async_manual_poll(self) -> None:
        await self.async_scan_mailbox(force=True)
        await self.async_refresh()

    def _read_tracking_data(self) -> Dict[str, Any]:
        try:
            with open(self.tracking_file, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except FileNotFoundError:
            self._ensure_tracking_file()
        except Exception as err:
            LOGGER.error("Tracking-Datei %s nicht lesbar: %s", self.tracking_file, err)
        return {"shipments": {}}

    def _read_tracking_numbers(
        self, data: Optional[Dict[str, Any]] = None
    ) -> List[str]:
        if data is None:
            data = self._read_tracking_data()
        numbers = list(self._tracking_numbers)
        shipments = data.get("shipments", {})
        if isinstance(shipments, dict):
            numbers.extend(shipments.keys())
        numbers = list(dict.fromkeys(numbers))
        deleted_numbers = getattr(self, "_deleted_numbers", None)
        if deleted_numbers is not None:
            deleted_numbers.difference_update(numbers)
        return numbers

    def _ensure_tracking_file(self) -> None:
        """Legt eine leere Tracking-Datei an, falls sie noch nicht existiert.

        Verhindert die wiederkehrende Warnung „Tracking-Datei nicht gefunden"
        bei frischen Einträgen, bevor der erste Mailbox-Scan Nummern gefunden hat.
        """
        try:
            os.makedirs(os.path.dirname(self.tracking_file) or ".", exist_ok=True)
            with open(self.tracking_file, "w", encoding="utf-8") as f:
                json.dump({"updated": None, "shipments": {}}, f, indent=2, ensure_ascii=False)
            LOGGER.info("Tracking-Datei angelegt: %s", self.tracking_file)
        except Exception as err:
            LOGGER.warning(
                "Tracking-Datei %s konnte nicht angelegt werden: %s",
                self.tracking_file,
                err,
            )

    @staticmethod
    def _status_code(shipment: Dict[str, Any]) -> str:
        return (shipment.get("status", {}).get("statusCode") or "").lower()

    @staticmethod
    def _in_delivery(shipment: Dict[str, Any]) -> bool:
        st = shipment.get("status", {})
        code = (st.get("statusCode") or "").lower()
        desc = (st.get("description") or "").lower()
        return code == "out-for-delivery" or "zustellfahrzeug" in desc or "zustellung erfolgt" in desc

    def is_in_delivery(self, shipment_number: str) -> bool:
        return self._in_delivery((self.data or {}).get(shipment_number, {}))

    def _polling_interval(
        self,
        request_count: int,
        shipments: Dict[str, Dict[str, Any]],
        now: datetime,
    ) -> timedelta:
        if any(
            self._status_code(shipment) != STATUS_DELIVERED
            and delivery_window_active(shipment, now)
            for shipment in shipments.values()
        ):
            interval = UPDATE_INTERVAL_DELIVERY_WINDOW
        elif any(self._in_delivery(shipment) for shipment in shipments.values()):
            interval = UPDATE_INTERVAL_DELIVERY
        else:
            interval = UPDATE_INTERVAL_NORMAL
        budget_minutes = ceil(
            1440 * max(1, request_count) / API_POLLING_DAILY_BUDGET
        )
        return timedelta(
            minutes=max(interval.total_seconds() / 60, budget_minutes)
        )

    async def _async_update_data(self) -> Dict[str, Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        tracking_data = self._read_tracking_data()
        numbers = self._read_tracking_numbers(tracking_data)
        previous = self.data or {}
        kept: Dict[str, Dict[str, Any]] = {}
        numbers_to_fetch = []
        for nr in numbers:
            delivered_at = self._delivered_cleanup.get(nr)
            if delivered_at is not None:
                if now - delivered_at <= DELIVERED_RETENTION and nr in previous:
                    kept[nr] = previous[nr]
                continue
            numbers_to_fetch.append(nr)
        self._delivered_cleanup = {
            nr: timestamp
            for nr, timestamp in self._delivered_cleanup.items()
            if nr in numbers
        }

        if numbers_to_fetch:
            self._api_poll_idle = False
            self._last_api_poll = now
            try:
                shipments = await self.api.async_track_all(numbers_to_fetch)
            except DHLTrackingRateLimitError as err:
                self._last_api_poll_success = False
                self.update_interval = max(
                    UPDATE_INTERVAL_DELIVERY,
                    err.retry_after or UPDATE_INTERVAL_DELIVERY,
                )
                raise UpdateFailed(f"DHL API-Limit erreicht: {err}") from err
            except DHLTrackingAuthError as err:
                self._last_api_poll_success = False
                raise UpdateFailed(f"DHL API-Key ungültig: {err}") from err
            except Exception as err:
                self._last_api_poll_success = False
                raise UpdateFailed(f"Fehler bei der DHL API: {err}") from err
            self._last_api_poll_success = True
        else:
            self._api_poll_idle = True
            shipments = {}

        for nr, shipment in shipments.items():
            if self._status_code(shipment) == STATUS_DELIVERED:
                self._delivered_cleanup.setdefault(nr, now)
            else:
                self._delivered_cleanup.pop(nr, None)
            kept[nr] = shipment

        stored_shipments = tracking_data.get("shipments", {})
        if isinstance(stored_shipments, dict):
            for nr, shipment in kept.items():
                stored = stored_shipments.get(nr)
                if not isinstance(stored, dict):
                    continue
                for role in ("sender", "receiver"):
                    party = stored.get(role)
                    if not isinstance(party, dict) or not party.get("name"):
                        continue
                    details = shipment.setdefault("details", {})
                    if not isinstance(details, dict):
                        continue
                    current = details.get(role)
                    if not isinstance(current, dict) or not current.get("name"):
                        details[role] = {
                            "name": party["name"],
                            "source": party.get("source", "imap mailwatch"),
                        }

        self.update_interval = self._polling_interval(
            len(numbers_to_fetch), kept, now
        )
        return kept

    def _remove_from_tracking_file(self, shipment_number: str) -> None:
        try:
            with open(self.tracking_file, encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            return
        shipments = data.get("shipments") or {}
        if shipment_number not in shipments:
            return
        del shipments[shipment_number]
        data["updated"] = datetime.now(timezone.utc).isoformat()
        temporary_file = self.tracking_file + ".tmp"
        with open(temporary_file, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
        os.replace(temporary_file, self.tracking_file)

    def _remove_registry_entries(self, shipment_number: str) -> None:
        if self._entry is None:
            return
        entity_registry = er.async_get(self.hass)
        prefix = f"{self._entry.entry_id}_{shipment_number}_"
        for entity in er.async_entries_for_config_entry(
            entity_registry, self._entry.entry_id
        ):
            if entity.unique_id.startswith(prefix):
                entity_registry.async_remove(entity.entity_id)
        device_registry = dr.async_get(self.hass)
        device = device_registry.async_get_device(
            identifiers={(DOMAIN, f"{self._entry.entry_id}_{shipment_number}")}
        )
        if device is not None:
            device_registry.async_remove_device(device.id)

    async def async_delete_parcel(self, shipment_number: str):
        await self.hass.async_add_executor_job(
            partial(self._remove_from_tracking_file, shipment_number)
        )
        if self._entry is not None and shipment_number in self._tracking_numbers:
            tracking_numbers = [
                number
                for number in self._tracking_numbers
                if number != shipment_number
            ]
            entry_data = dict(self._entry.data)
            entry_data[CONF_TRACKING_NUMBERS] = tracking_numbers
            self.hass.config_entries.async_update_entry(
                self._entry, data=entry_data
            )
            self._tracking_numbers = tracking_numbers
        self._delivered_cleanup.pop(shipment_number, None)
        self._deleted_numbers.add(shipment_number)
        self._remove_registry_entries(shipment_number)
        data = dict(self.data or {})
        data.pop(shipment_number, None)
        self.async_set_updated_data(data)
        LOGGER.info("Parcel %s manually deleted", shipment_number)
