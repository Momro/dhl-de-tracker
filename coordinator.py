import json
from datetime import datetime, timedelta
from functools import partial
from typing import Any, Dict, List, Optional

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    LOGGER,
    UPDATE_INTERVAL_NORMAL,
    UPDATE_INTERVAL_DELIVERY,
    MAIL_SCAN_INTERVAL,
    STATUS_DELIVERED,
)
from .api import DHLTrackingApi, DHLTrackingAuthError
from .mailscan import fetch_new_numbers, merge_into_json


class DHLTrackingDataUpdateCoordinator(DataUpdateCoordinator):
    """Pollt die Unified Tracking API für manuelle Nummern und die Tracking-Datei.

    Optional (IMAP konfiguriert): scannt vorher alle 15 Min das DHL-Postfach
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
        self._tracking_numbers = tracking_numbers or []
        self._imap_cfg = imap_cfg
        self._allowed_senders = allowed_senders
        self._last_mail_scan: Optional[datetime] = None
        self._delivered_cleanup: Dict[str, datetime] = {}

    async def _async_scan_mailbox(self) -> None:
        """IMAP-Scan im Executor (imaplib blockiert), merged in die Tracking-Datei."""
        if not self._imap_cfg:
            return
        now = datetime.now()
        if self._last_mail_scan and now - self._last_mail_scan < MAIL_SCAN_INTERVAL:
            return
        self._last_mail_scan = now
        try:
            nums = await self.hass.async_add_executor_job(
                partial(fetch_new_numbers, self._imap_cfg, True, self._allowed_senders)
            )
            if nums:
                added = await self.hass.async_add_executor_job(
                    partial(merge_into_json, self.tracking_file, nums)
                )
                LOGGER.info("Mailbox-Scan: %d Sendungsnummern gefunden, %d neu", len(nums), added)
        except Exception as err:
            LOGGER.warning("Mailbox-Scan (IMAP) fehlgeschlagen: %s", err)

    def _read_tracking_numbers(self) -> List[str]:
        numbers = list(self._tracking_numbers)
        try:
            with open(self.tracking_file, encoding="utf-8") as f:
                data = json.load(f)
            numbers.extend(data.get("shipments", {}).keys())
        except FileNotFoundError:
            if not numbers:
                LOGGER.warning("Tracking-Datei nicht gefunden: %s", self.tracking_file)
        except Exception as err:
            LOGGER.error("Tracking-Datei %s nicht lesbar: %s", self.tracking_file, err)
        return list(dict.fromkeys(numbers))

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
        return self._in_delivery(self.data.get(shipment_number, {}))

    async def _async_update_data(self) -> Dict[str, Dict[str, Any]]:
        await self._async_scan_mailbox()
        numbers = self._read_tracking_numbers()
        try:
            shipments = await self.api.async_track_all(numbers)
        except DHLTrackingAuthError as err:
            raise UpdateFailed(f"DHL API-Key ungültig: {err}") from err
        except Exception as err:
            raise UpdateFailed(f"Fehler bei der DHL API: {err}") from err

        now = datetime.now()
        kept: Dict[str, Dict[str, Any]] = {}
        for nr, s in shipments.items():
            if self._status_code(s) == STATUS_DELIVERED:
                # Zugestellte Sendungen nach 7 Tagen ausblenden
                if nr not in self._delivered_cleanup:
                    self._delivered_cleanup[nr] = now
                if now - self._delivered_cleanup[nr] > timedelta(days=7):
                    continue
            else:
                self._delivered_cleanup.pop(nr, None)
            kept[nr] = s

        self.update_interval = (
            UPDATE_INTERVAL_DELIVERY
            if any(self._in_delivery(s) for s in kept.values())
            else UPDATE_INTERVAL_NORMAL
        )
        return kept

    async def async_delete_parcel(self, shipment_number: str):
        """Manually delete a parcel from the current view."""
        if shipment_number in (self.data or {}):
            data = dict(self.data)
            del data[shipment_number]
            self.async_set_updated_data(data)
            LOGGER.info("Parcel %s manually deleted", shipment_number)
