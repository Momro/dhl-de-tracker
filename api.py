from typing import Any, Dict, List, Optional
import aiohttp
from .const import TRACK_API_URL, LOGGER


class DHLTrackingApiError(Exception):
    """Allgemeiner Fehler der DHL API."""


class DHLTrackingAuthError(DHLTrackingApiError):
    """API-Key abgelehnt (401/403) — Entry muss neu konfiguriert werden."""


class DHLTrackingApi:
    """Client für die DHL Shipment Tracking - Unified API.

    Authentifizierung nur per Header 'DHL-API-Key' (Consumer Key der App im
    DHL Developer Portal). Liefert u. a. DHL Paket DE (service 'parcel-de').
    """

    def __init__(self, api_key: str, session: aiohttp.ClientSession):
        self._api_key = api_key
        self._session = session

    async def async_track(self, tracking_number: str) -> Optional[Dict[str, Any]]:
        """Liefert den Shipment-Datensatz oder None, wenn die Nummer unbekannt ist."""
        headers = {"DHL-API-Key": self._api_key, "Accept": "application/json"}
        params = {"trackingNumber": tracking_number, "language": "de"}
        try:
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
            except DHLTrackingAuthError:
                raise
            except DHLTrackingApiError as err:
                LOGGER.warning("Tracking %s fehlgeschlagen: %s", nr, err)
        return result
