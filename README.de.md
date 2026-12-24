# DHL Tracking (Home Assistant Custom Integration)

> **Sprache:** Deutsch (dieses Dokument) · [English version](README.md)

Custom Integration `dhl_tracking` für Home Assistant: Sendungsverfolgung über die offizielle
**DHL Shipment Tracking - Unified API** (`https://api-eu.dhl.com/track/shipments`, Auth nur per
`DHL-API-Key`-Header). Deckt DHL Paket DE (`service: parcel-de`) und DHL Express ab.

> Dieses Projekt ist vollständig **vibe coded** mit **Vibe** von Mistral AI.

## Voraussetzungen
- DHL Developer Portal (developer.dhl.com) → App mit API **„Shipment Tracking - Unified“** anlegen
  → **Consumer Key** kopieren (das ist der `DHL-API-Key`)
- Optional: dediziertes IMAP-Postfach, in das DHL-Benachrichtigungen weitergeleitet werden
  (Gmail: App-Passwort). Die Integration pollt es **selbst im einstellbaren Intervall**
  (1, 5, 15, 30 oder 60 Minuten; Default 15) und sammelt Sendungsnummern automatisch —
  kein externer Cron nötig.
- **Absender-Allowlist** (Default `@dhl.de`): nur Mails erlaubter Absender werden ausgewertet —
  `noreply@dhl.de` = exakte Adresse, `@dhl.de` = ganze Domain (Anti-Spoofing-getestet)

## Installation
- `custom_components/dhl_tracking/` nach `/config/custom_components/` kopieren (z. B. per SMB), HA neu starten
- HA: Einstellungen → Geräte & Dienste → Integration hinzufügen → „DHL Tracking"
- Config Flow: DHL-API-Key, optional kommagetrennte Sendungsnummern, IMAP-Zugang (Host/Port/User/Pass/Postfach), Mail-Intervall + Pfad zur Tracking-Datei

## Mehrere Einträge / Postfächer
- Pro Postfach einen eigenen Eintrag anlegen: Einstellungen → Geräte & Dienste → Integration hinzufügen → „DHL Tracking" (beliebig oft wiederholbar)
- Einträge heißen automatisch `DHL Tracking (<user>@<host>)`; dasselbe Postfach (User@Host/Postfach) kann nicht doppelt angelegt werden
- **Pro Eintrag eine eigene Tracking-Datei konfigurieren** (z. B. `/config/dhl_tracking_numbers_2.json`), damit sich die Einträge nicht dieselben Nummern teilen
- Entitäten und Geräte sind pro Eintrag getrennt (Unique-IDs enthalten die Eintrags-ID) — gleiche Sendungsnummern in zwei Einträgen kollidieren nicht

## Bestehenden Eintrag ändern
- HA: Einstellungen → Geräte & Dienste → **DHL Tracking** → **Konfigurieren**
- Sendungsnummern direkt kommagetrennt eintragen; der API-Key allein kann keine Account-Sendungen auflisten
- API-Key und IMAP-Passwort leer lassen, um die gespeicherten Werte zu behalten
- IMAP-Host leeren, um den Mailbox-Scan zu deaktivieren
- Mail-Polling auf 1, 5, 15, 30 oder 60 Minuten einstellen
- **Unterordner:** Vollständigen Pfad angeben (z. B. `INBOX.Benachrichtigungen.DHL-Weiterleitung`); das Trennzeichen hängt vom Server ab (`.` oder `/`)
- Nach dem Speichern lädt HA die Integration automatisch neu und erstellt die Entitäten

## Mails manuell prüfen
- Bei konfiguriertem IMAP erscheint der Button **„Mails jetzt prüfen“**.
- Der Button ignoriert das Intervall einmalig, liest ungelesene Mails und aktualisiert danach die DHL-Sendungsdaten sofort.
- Neu gefundene Sendungen erhalten ohne weiteren Reload ihre Sensoren und Buttons.
- Fehler werden im HA-Log protokolliert; der manuelle Aufruf bricht mit einer Fehlermeldung ab.

## Sendungsnummern-Erkennung
- Gelesen werden nur **ungelesene** Mails im konfigurierten Postfach; verarbeitete Mails werden als gelesen markiert.
- Zuerst prüft die **Absender-Allowlist** die echte From-Adresse (Default `@dhl.de`). **Bei weitergeleiteten Mails:** Steht statt DHL deine eigene Adresse als Absender drin, trage diese zusätzlich ein (z. B. `@dhl.de, user@example.org`).
- Gesucht wird in Betreff und Text (**Plaintext und HTML**) nach Mustern: `piececode=…`/`wc=…` aus Tracking-Links, `Sendungsnummer(n): …`, `JD…`/`JJD…`; als Fallback lange Ziffernfolgen (10–20 Stellen).

### Optionale Absender- und Empfängernamen aus Mails
- Geeignete DHL-Versandbenachrichtigungen liefern Namen aus der Begrüßung (`Hallo …,`) und der Absenderphrase (`Ihre … Sendung ist unterwegs`). Andere Mail-Layouts werden ignoriert.
- Die Zuordnung erfolgt nur, wenn dieselbe Mail genau eine eindeutige Sendungsnummer enthält. Mails mit mehreren Nummern liefern weiterhin Sendungsnummern, aber keine Parteien-Metadaten.
- Lokal in der Tracking-JSON werden ausschließlich Name und Quelle `imap mailwatch` gespeichert. Volle Mails, Tracking-Links und Adressen werden von dieser Funktion nicht gespeichert.
- Die Sensoren `DHL Absender <nr>` und `DHL Empfänger <nr>` werden nur bei vorhandenem Namen erzeugt, auch nach einem späteren Scan. Ohne Metadaten entsteht kein Parteien-Sensor.
- Es gilt weiterhin: Nur ungelesene Mails werden verarbeitet. Für einen erneuten Versuch eine geeignete Mail als ungelesen markieren und die manuelle Mail-Prüfung starten.

## Datenfluss (alles in der Integration)
```
Manuelle Nummern ───────────────────────────────┐
DHL-Mail → IMAP-Postfach → mailscan (konfiguriertes Intervall, in HA) → /config/dhl_tracking_numbers.json
   → Coordinator liest Konfiguration + Datei → api-eu.dhl.com/track/shipments pro Nummer → Sensoren in HA
```

`tools/mailwatch.py` bleibt als Standalone-CLI für Dev/Tests (`--config` zeigt auf eine env-Datei).

## Entities
- Button `Mails jetzt prüfen` (integration-weit, nur mit IMAP-Konfiguration) — manueller Abruf auch bei pausierter Automatik
- Switch `DHL Automatischer Mailabruf` (nur mit IMAP-Konfiguration) — startet/stoppt den zeitgesteuerten Abruf; Einstellung bleibt erhalten
- Sensor `DHL Letzte API-Abfrage` — Zeitpunkt des letzten tatsächlichen DHL-API-Pollings (UTC)
- Binary Sensor `DHL API-Abfrage erfolgreich` — AN bei Erfolg, AUS bei Fehler, neutral im Leerlauf (`status: idle`)
- Sensor `DHL Letzter Mailabruf` (nur mit IMAP-Konfiguration) — Zeitpunkt des letzten Mailabrufs (UTC)
- Binary Sensor `DHL Mailabruf erfolgreich` (nur mit IMAP-Konfiguration) — Ergebnis des letzten Abrufs; bei pausierter Automatik neutral (`status: disabled`)

### Pro Sendungsnummer
- Sensor `DHL Status <nr>` — deutscher Statustext; Attribute: statusCode, statusDetailed, Events (Top 10), Produkt, Gewicht, serviceUrl
- Sensor `DHL letzter Scan <nr>` — neuester Event (Timestamp, Beschreibung, Ort)
- Sensor `DHL Lieferzeitfenster <nr>` — formatiertes Zeitfenster aus `estimatedDeliveryTimeFrame`, mit Rohwerten und Bemerkung als Attributen; ohne zusätzliche API-Aufrufe
- Bedingte Sensoren `DHL Absender <nr>` und `DHL Empfänger <nr>` — Namen aus geeigneten Mails, mit `source: imap mailwatch`; nur bei vorhandenem Namen erzeugt
- Binary Sensor `DHL in Zustellung <nr>` — AN während Zustellung
- Button `Paket löschen <nr>` — entfernt die Nummer aus Konfiguration/Tracking-Datei sowie alle Entitäten und das Sendungsgerät

Die öffentliche Unified API liefert für Paket-DE keine Absender- oder Empfängernamen an Empfänger. Abweichende Angaben in der DHL-App stammen aus einem anderen Datenumfang und können über diese API nicht abgerufen werden. Die Business-API ist auf Sendungen des eigenen Geschäftskundenkontos beschränkt. Die optionalen Parteien-Sensoren oben verwenden ausschließlich geeignete Mail-Inhalte, keine zusätzlichen API-Daten.

Zugestellte Sendungen bleiben sieben Tage mit dem finalen Status **„Zugestellt“** sichtbar und werden in dieser Zeit nicht erneut abgefragt. Danach werden sie automatisch ausgeblendet; **„Paket löschen“** entfernt sie sofort vollständig.

## API-Limit und Polling
- Innerhalb eines aktiven Lieferzeitfensters beträgt das Intervall 10 Minuten, sonst während der Zustellung 30 Minuten und im Normalbetrieb 60 Minuten. Bei mehreren Sendungen wird es automatisch verlängert; das planmäßige Polling ist auf 200 Aufrufe/Tag pro Eintrag ausgelegt.
- Anfragen an denselben API-Key haben mindestens 5 Sekunden Abstand. Zähler und letzter Request werden in Home Assistant gespeichert und von allen Einträgen mit demselben Key geteilt.
- Das hinterlegte Limit von 250 Aufrufen pro UTC-Tag wird pro API-Key geteilt durchgesetzt. Bei HTTP 429 wird `Retry-After` berücksichtigt.
- Sind keine Sendungen abzufragen, wird die API nicht aufgerufen. Die API-Anzeige wechselt dann in den neutralen Leerlauf, statt einen Fehler zu melden.
- Live-Standort und restliche Zustellstopps sind nicht Teil der offiziellen Unified API und daher nicht enthalten.

## Hinweise
- **Update auf 2.0.0:** Entitäten-Unique-IDs enthalten jetzt die Eintrags-ID. Bestehende
  Entitäten werden dadurch **einmalig neu angelegt** — alter Verlauf und individuelle
  Anpassungen (Namen, Icons) gehen verloren; die alten, nicht mehr benötigten Entitäten
  können in HA entfernt werden.
- Keine Secrets ins Repo committen — API-Keys liegen lokal in `/vibe/keys/`
- Die Unified API macht Fuzzy-Matching bei unbekannten Nummern; die Integration akzeptiert
  nur exakte `id`/`pieceIds`-Treffer (Datenschutz)
- Live-Test: `DHL_API_KEY=<consumer key> python3 dev/test_tracking_unified.py`
- Die alte OAuth/Inbox-Variante (Config-Flow v1) ist abgelöst; bestehende Entries migrieren
  automatisch (`async_migrate_entry`)

## Lizenz
Dieses Projekt steht unter der **Apache License 2.0** — siehe [LICENSE](LICENSE).
Copyright 2026 Momro
