#!/usr/bin/env python3
"""Live-Test gegen die DHL Shipment Tracking - Unified API (api-eu.dhl.com/track/shipments).

Aufruf:
    DHL_API_KEY=<consumer-key> python3 dev/test_tracking_unified.py [sendungsnummer ...]

Ohne Nummern werden alle aus ../tracking_numbers.json getestet.
API-Key kommt aus dem DHL Developer Portal (App mit "Shipment Tracking - Unified").
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API_URL = "https://api-eu.dhl.com/track/shipments"
HERE = os.path.dirname(os.path.abspath(__file__))
TRACKING_FILE = os.path.join(HERE, "..", "tracking_numbers.json")


def track(api_key: str, nr: str) -> dict:
    url = f"{API_URL}?trackingNumber={urllib.parse.quote(nr)}&language=de"
    req = urllib.request.Request(
        url, headers={"DHL-API-Key": api_key, "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> None:
    api_key = os.environ.get("DHL_API_KEY", "").strip()
    if not api_key:
        sys.exit("Umgebungsvariable DHL_API_KEY fehlt")
    numbers = sys.argv[1:]
    if not numbers:
        with open(TRACKING_FILE, encoding="utf-8") as f:
            numbers = list(json.load(f).get("shipments", {}).keys())
    print(f"Teste {len(numbers)} Sendungsnummer(n) gegen {API_URL}")
    for nr in numbers:
        try:
            data = track(api_key, nr)
        except urllib.error.HTTPError as e:
            print(f"{nr}: HTTP {e.code} {e.read()[:120].decode('utf-8', 'replace')}")
            continue
        shipments = data.get("shipments", [])
        if not shipments:
            print(f"{nr}: keine Sendung gefunden")
            continue
        for s in shipments:
            ids = [str(s.get("id"))] + [
                str(p) for p in (s.get("details", {}).get("pieceIds") or [])
            ]
            match = "EXAKT" if nr in ids else "FUZZY (ignoriert)"
            st = s.get("status", {})
            print(
                f"{nr} [{match}] service={s.get('service')} "
                f"status={st.get('statusCode')} ({st.get('status')}) "
                f"{st.get('description')!r} @ {st.get('timestamp')} "
                f"events={len(s.get('events', []))}"
            )
            if nr in ids:
                for e in s.get("events", [])[:5]:
                    print(
                        f"    - {e.get('timestamp')} {e.get('statusCode')} "
                        f"{(e.get('description') or '')[:90]}"
                    )


if __name__ == "__main__":
    main()
