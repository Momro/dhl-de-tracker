# DHL Germany Home Assistant Integration - Statusbericht (Update 30. April 2026)

## Aktueller Stand
Wir haben die Integration auf einen **manuellen OAuth-Flow** umgestellt, um die Blockaden durch Akamai und falsche Redirect-URIs zu umgehen. Die Integration wurde in **"DHL-Tracking-Neu"** (Domain: `dhl_tracking`) umbenannt, um Caching-Probleme in Home Assistant zu lösen.

### Technische Details
- **Pfad:** `/config/custom_components/dhl_tracking/`
- **Authentifizierung:** Manuelle Eingabe der Redirect-URL nach dem Login.
- **Client-ID:** `a4bd86e5-16b9-412d-9180-3f0935061868` (Offizieller DHL Web Client).
- **Deployment:** Erfolgreich per SMB auf `192.168.1.100`.

### Erreichte Meilensteine
1.  **Cache-Fix:** Umbenennung und Bereinigung des `__pycache__` hat das Interface-Problem gelöst.
2.  **UI-Fix:** Login-Link wird jetzt direkt in der HA-Oberfläche (V5) angezeigt.
3.  **URL-Parsing:** Die `config_flow.py` kann nun Autorisierungs-Codes aus verschiedenen URL-Formaten (Query & Fragment) extrahieren.

### Aktuelle Blockade (Blank Page)
Die DHL-Login-Seite bleibt beim Aufruf weiß. Die Browser-Konsole zeigt Janrain/Akamai-Fehler:
`Unable to find the field textPasswordTitle in the flow`.
**Ursache:** Der Janrain-UI-Flow benötigt zusätzliche Parameter wie `state`, `nonce`, `ui_locales` oder einen spezifischen `flow`-Parameter (`ciam_flow_001`), um die Felder korrekt zu rendern. Ohne diese "weiß" die Seite nicht, welche Texte sie anzeigen soll.

### Deine Daten
- **API-Key / Secret / DHL-Login:** ausgelagert nach `/vibe/keys/dhl-credentials.txt` (chmod 600)

### Nächste Schritte
1.  **Login-URL vervollständigen:** In `config_flow.py` die Parameter `state` (Base64-JSON) und `nonce` hinzufügen, wie sie in `dhl_final_test.py` erfolgreich genutzt wurden.
2.  **Token-Austausch prüfen:** Sobald die URL-Eingabe klappt, muss der Austausch des Codes gegen ein Token in `_async_create_entry_from_code` verifiziert werden (eventuell muss die `REDIRECT_URI` beim POST-Request angepasst werden).
3.  **Bereinigung:** Den alten Ordner `dhl_germany` auf dem HA-Server endgültig löschen (ist teilweise bereits geschehen).

*Alles für morgen vorbereitet. Gute Nacht!*

---

# Update 2026-11-25 — Shipment Tracking - Unified API freigeschaltet

DHL hat die API **„Shipment Tracking - Unified"** im Developer Portal freigegeben.
Die Integration ist komplett darauf umgestellt (kein OAuth/Janrain-Scraping mehr):

- **Endpunkt:** `GET https://api-eu.dhl.com/track/shipments?trackingNumber=<nr>&language=de`
- **Auth:** Header `DHL-API-Key: <Consumer Key>` (aus `dhl-devportal.txt`, nicht committen!)
- **Live verifiziert** (dev/test_tracking_unified.py): Sendung `00340434730354874292` →
  `service=parcel-de`, status `delivered` („Die Sendung wurde zugestellt."), 6 Events auf Deutsch
- **Fuzzy-Match-Guard:** die API liefert bei unbekannten Nummern teils fremde Sendungen —
  api.py akzeptiert nur exakte `id`/`pieceIds`-Treffer
- **Config Flow v2:** nur API-Key + optionaler Pfad zur Tracking-Datei; v1-Entries migrieren automatisch
- **Neu:** application_credentials.py entfernt (kein OAuth mehr), manifest v1.4.0
- Alte `api.dhl.com/track/shipments` mit Basic Auth (apiKey:secret aus dhl-credentials.txt) → HTTP 404, wird nicht mehr benötigt

## Nächste Schritte
1. Consumer Key als `DHL-API-Key` in HA eintragen, Tracking-Datei nach `/config/dhl_tracking_numbers.json` (mailwatch.py: `OUT_FILE` anpassen)
2. mailwatch.py auf dem Host als Cron laufen lassen (neue Sendungsnummern landen automatisch in der Datei)

---

# Update 2026-11-25 (2) — Mailwatch in die Integration verlagert (v1.5.0, Config Flow v3)

Kein externer Cron mehr nötig: Die Integration scannt das DHL-Postfach **selbst**.

- **Neu:** `mailscan.py` (stdlib imaplib, läuft im HA-Executor) — UNSEEN-Mails lesen,
  DHL-Absender erkennen, Sendungsnummern per Regex (piececode/wc/Sendungsnummer/JD) ziehen,
  in die Tracking-Datei mergen (Duplikate werden ignoriert). Getestet live gegen das echte
  Postfach (Login OK; aktuell keine ungelesenen DHL-Mails) + Merge-Test bestanden.
- **Coordinator:** IMAP-Scan alle 15 Min (MAIL_SCAN_INTERVAL) vor dem API-Poll, dann
  `track_all` über alle Nummern aus der Datei
- **Config Flow v3:** IMAP-Felder optional (Host/Port/User/Pass/Mailbox); ohne IMAP-Host
  verhält sich v3 wie v2 (nur Datei lesen). Migration v1→v2→v3 in `async_migrate_entry`
- `tools/mailwatch.py` bleibt als Dev-CLI (nutzt dieselbe mailscan-Logik via --config)

---

# Update 2026-11-25 (3) — Absender-Allowlist für den IMAP-Scan (v1.6.0, Config Flow v4)

Damit nicht jeder, der an das DHL-Postfach schreibt, Sendungsnummern einschleusen kann:

- **Config Flow v4:** Feld „Erlaubte Absender“ (komma-getrennt), Default `@dhl.de`.
  `@dhl.de` matcht die ganze Domain, `noreply@dhl.de` nur diese exakte Adresse.
  Vergleich gegen die echte Absender-Adresse (parseaddr, case-insensitive) —
  Domain-Spoofing wie `fake@dhl.de.evil.com` wird abgelehnt (getestet).
- Leer lassen = alte Heuristik (Absender+Betreff enthält DHL-Keywords).
  Migration v3→v4 setzt Default `@dhl.de`.
- 9 Testfälle gegen is_dhl_mail bestanden (Domain-Match, exakter Match, Spoofing, Fallback).
