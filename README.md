# DHL Tracking (Home Assistant Custom Integration)

Custom Integration `dhl_tracking` für Home Assistant: Sendungsverfolgung über die offizielle
**DHL Shipment Tracking - Unified API** (`https://api-eu.dhl.com/track/shipments`, Auth nur per
`DHL-API-Key`-Header). Deckt DHL Paket DE (`service: parcel-de`) und DHL Express ab.

## Konzept und Datenfluss

Die Integration führt zwei Quellen für Sendungsnummern zusammen und fragt deren Status zentral über die DHL-API ab:

```text
DHL-E-Mails → IMAP-Abruf → Tracking-Datei ┐
                                          ├→ Coordinator → DHL Unified API → Sensoren & Buttons
Manuelle Sendungsnummern ────────────────┘
```

1. **Nummernerfassung:** Manuelle Nummern kommen aus der Konfiguration. Bei aktiviertem IMAP werden DHL-E-Mails automatisch im eingestellten Minutenintervall gelesen und neue Nummern in der Tracking-Datei ergänzt.
2. **Zusammenführen:** Der Coordinator liest sowohl die manuellen Nummern als auch die Tracking-Datei und entfernt Duplikate.
3. **Statusanzeige:** Für jede Nummer fragt er die DHL Unified API ab und aktualisiert die Sensoren und Buttons in Home Assistant.

`tools/mailwatch.py` bleibt als Standalone-CLI für Dev/Tests (`--config` zeigt auf eine env-Datei).

## Voraussetzungen
- DHL Developer Portal (developer.dhl.com) → App mit API **„Shipment Tracking - Unified“** anlegen
  → **Consumer Key** kopieren (das ist der `DHL-API-Key`)
- Optional: dediziertes IMAP-Postfach, in das DHL-Benachrichtigungen weitergeleitet werden
  (Gmail: App-Passwort). Die Integration pollt es **selbst im einstellbaren Intervall**
  (frei einstellbar in ganzen Minuten; Default 15) und sammelt Sendungsnummern automatisch —
  kein externer Cron nötig.
- **Absender-Allowlist** (Default `@dhl.de`): nur Mails erlaubter Absender werden ausgewertet —
  `noreply@dhl.de` = exakte Adresse, `@dhl.de` = ganze Domain (Anti-Spoofing-getestet)

## Installation
- `custom_components/dhl_tracking/` nach `/config/custom_components/` kopieren (z. B. per SMB), HA neu starten
- HA: Einstellungen → Geräte & Dienste → Integration hinzufügen → „DHL Tracking"
- Config Flow: DHL-API-Key, optional kommagetrennte Sendungsnummern, IMAP-Zugang (Host/Port/User/Pass/Postfach), Mail-Intervall + Pfad zur Tracking-Datei

## Bestehenden Eintrag ändern
- HA: Einstellungen → Geräte & Dienste → **DHL Tracking** → **Konfigurieren**
- Sendungsnummern direkt kommagetrennt eintragen; der API-Key allein kann keine Account-Sendungen auflisten
- API-Key und IMAP-Passwort leer lassen, um die gespeicherten Werte zu behalten
- IMAP-Host leeren, um den Mailbox-Scan zu deaktivieren
- Mail-Polling in ganzen Minuten einstellen (Default 15)
- Nach dem Speichern lädt HA die Integration automatisch neu und erstellt die Entitäten

## Mails manuell prüfen
- Bei konfiguriertem IMAP erscheint der Button **„Mails jetzt prüfen“**.
- Der Button ignoriert das Intervall einmalig, liest ungelesene Mails und aktualisiert danach die DHL-Sendungsdaten sofort.
- Neu gefundene Sendungen erhalten ohne weiteren Reload ihre Sensoren und Buttons.
- Fehler werden im HA-Log protokolliert; der manuelle Aufruf bricht mit einer Fehlermeldung ab.

## Entities
- Button `Mails jetzt prüfen` (integration-weit, nur mit IMAP-Konfiguration)

### Pro Sendungsnummer
- Sensor `DHL Status <nr>` — deutscher Statustext; Attribute: statusCode, statusDetailed, Events (Top 10), Produkt, Gewicht, serviceUrl
- Sensor `DHL letzter Scan <nr>` — neuester Event (Timestamp, Beschreibung, Ort)
- Binary Sensor `DHL in Zustellung <nr>` — AN während Zustellung (dann 5-Minuten-Polling, sonst 60 Min)
- Button `Paket löschen <nr>`

Zugestellte Sendungen werden nach 7 Tagen automatisch ausgeblendet.

## Hinweise
- Keine Secrets ins Repo committen — API-Keys liegen lokal in `/vibe/keys/`
- Die Unified API macht Fuzzy-Matching bei unbekannten Nummern; die Integration akzeptiert
  nur exakte `id`/`pieceIds`-Treffer (Datenschutz)
- Live-Test: `DHL_API_KEY=<consumer key> python3 dev/test_tracking_unified.py`
- Die alte OAuth/Inbox-Variante (Config-Flow v1) ist abgelöst; bestehende Entries migrieren
  automatisch (`async_migrate_entry`)
