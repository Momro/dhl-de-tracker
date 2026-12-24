import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import aiohttp
from homeassistant.helpers.storage import Store

from .const import (
    API_DAILY_CALL_LIMIT,
    API_REQUEST_INTERVAL,
    LOGGER,
    TRACK_API_URL,
)


class DHLTrackingApiError(Exception):
    """Allgemeiner Fehler der DHL API."""


class DHLTrackingAuthError(DHLTrackingApiError):
    """API-Key abgelehnt (401/403) — Entry muss neu konfiguriert werden."""


class DHLTrackingRateLimitError(DHLTrackingApiError):
    def __init__(self, message: str, retry_after: Optional[timedelta] = None):
        super().__init__(message)
        self.retry_after = retry_after


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _retry_after(value: Optional[str]) -> Optional[timedelta]:
    try:
        return timedelta(seconds=max(0, int(value)))
    except (TypeError, ValueError):
        return None


class DHLTrackingApiRateLimiter:
    def __init__(self, hass=None, storage_key: str = ""):
        self._store = (
            Store(hass, 1, f"dhl_tracking_api_quota_{storage_key}")
            if hass is not None
            else None
        )
        self._lock = asyncio.Lock()
        self._loaded = False
        self._day = ""
        self._count = 0
        self._last_request: Optional[datetime] = None

    async def _async_load(self, now: datetime) -> None:
        if self._loaded:
            return
        data = None
        if self._store is not None:
            try:
                data = await self._store.async_load()
            except Exception as err:
                LOGGER.warning("API-Limitstand konnte nicht geladen werden: %s", err)
        today = now.date().isoformat()
        if isinstance(data, dict) and data.get("day") == today:
            count = data.get("count")
            if (
                isinstance(count, int)
                and not isinstance(count, bool)
                and 0 <= count <= API_DAILY_CALL_LIMIT
            ):
                self._count = count
            value = data.get("last_request")
            if isinstance(value, str):
                try:
                    last_request = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    if last_request.tzinfo is None:
                        last_request = last_request.replace(tzinfo=timezone.utc)
                    self._last_request = last_request.astimezone(timezone.utc)
                except ValueError:
                    pass
        self._day = today
        self._loaded = True

    async def _async_save(self) -> None:
        if self._store is None:
            return
        data = {
            "day": self._day,
            "count": self._count,
            "last_request": (
                self._last_request.isoformat() if self._last_request else None
            ),
        }
        try:
            await self._store.async_save(data)
        except Exception as err:
            LOGGER.warning("API-Limitstand konnte nicht gespeichert werden: %s", err)

    async def async_acquire(self) -> None:
        async with self._lock:
            now = _utcnow()
            await self._async_load(now)
            today = now.date().isoformat()
            if self._day != today:
                self._day = today
                self._count = 0
                self._last_request = None
            if self._count >= API_DAILY_CALL_LIMIT:
                reset = (now + timedelta(days=1)).replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                raise DHLTrackingRateLimitError(
                    "DHL API-Tageslimit erreicht", reset - now
                )
            if self._last_request is not None:
                wait = API_REQUEST_INTERVAL.total_seconds() - (
                    now - self._last_request
                ).total_seconds()
                if wait > 0:
                    await asyncio.sleep(wait)
                    now = _utcnow()
                    today = now.date().isoformat()
                    if self._day != today:
                        self._day = today
                        self._count = 0
                        self._last_request = None
            self._last_request = now
            self._count += 1
            await self._async_save()


class DHLTrackingApi:
    """Client für die DHL Shipment Tracking - Unified API.

    Authentifizierung nur per Header 'DHL-API-Key' (Consumer Key der App im
    DHL Developer Portal). Liefert u. a. DHL Paket DE (service 'parcel-de').
    """

    def __init__(
        self,
        api_key: str,
        session: aiohttp.ClientSession,
        rate_limiter: Optional[DHLTrackingApiRateLimiter] = None,
        recipient_postal_code: Optional[str] = None,
    ):
        self._api_key = api_key
        self._session = session
        self._rate_limiter = rate_limiter or DHLTrackingApiRateLimiter()
        self._recipient_postal_code = (recipient_postal_code or "").strip()

    async def async_track(self, tracking_number: str) -> Optional[Dict[str, Any]]:
        """Liefert den Shipment-Datensatz oder None, wenn die Nummer unbekannt ist."""
        headers = {"DHL-API-Key": self._api_key, "Accept": "application/json"}
        params = {"trackingNumber": tracking_number, "language": "de"}
        if self._recipient_postal_code:
            params["recipientPostalCode"] = self._recipient_postal_code
        try:
            await self._rate_limiter.async_acquire()
            async with self._session.get(
                TRACK_API_URL,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (401, 403):
                    raise DHLTrackingAuthError(f"DHL API-Key abgelehnt (HTTP {resp.status})")
                if resp.status == 404:
                    return None
                if resp.status == 429:
                    raise DHLTrackingRateLimitError(
                        "DHL API-Limit erreicht (HTTP 429)",
                        _retry_after(resp.headers.get("Retry-After")),
                    )
                if resp.status != 200:
                    raise DHLTrackingApiError(
                        f"DHL API HTTP {resp.status}: {(await resp.text())[:200]}"
                    )
                data = await resp.json()
        except DHLTrackingApiError:
            raise
        except Exception as err:
            raise DHLTrackingApiError(f"DHL API Request fehlgeschlagen: {err}") from err

        shipments = data.get("shipments") or []
        # Fuzzy-Match-Guard: bei unbekannten Nummern liefert die API manchmal
        # fremde Sendungen. Nur exakte id/pieceIds-Treffer akzeptieren.
        for s in shipments:
            ids = [str(s.get("id", ""))]
            ids += [str(p) for p in (s.get("details", {}).get("pieceIds") or [])]
            if str(tracking_number) in ids:
                return s
        LOGGER.warning("Keine exakte Sendung für %s (Fuzzy-Match ignoriert)", tracking_number)
        return None

    async def async_track_all(self, tracking_numbers: List[str]) -> Dict[str, Dict[str, Any]]:
        """Trackt alle Nummern. Auth-Fehler werfen durch, Einzelfehler werden geloggt."""
        result: Dict[str, Dict[str, Any]] = {}
        for nr in tracking_numbers:
            try:
                s = await self.async_track(nr)
                if s is not None:
                    result[nr] = s
            except (DHLTrackingAuthError, DHLTrackingRateLimitError):
                raise
            except DHLTrackingApiError as err:
                LOGGER.warning("Tracking %s fehlgeschlagen: %s", nr, err)
        return result
