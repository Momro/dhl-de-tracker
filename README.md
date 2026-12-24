# DHL Tracking (Home Assistant Custom Integration)

> **Language:** English (this document) · [Deutsche Version](README.de.md)

Custom integration `dhl_tracking` for Home Assistant: shipment tracking via the official
**DHL Shipment Tracking - Unified API** (`https://api-eu.dhl.com/track/shipments`, auth only via
`DHL-API-Key` header). Covers DHL Paket DE (`service: parcel-de`) and DHL Express.

> This project is entirely **vibe coded** with **Vibe** by Mistral AI.

## Prerequisites
- DHL Developer Portal (developer.dhl.com) → create an app with the **"Shipment Tracking - Unified"** API
  → copy the **Consumer Key** (this is your `DHL-API-Key`)
- Optional: a dedicated IMAP mailbox that DHL notifications are forwarded to
  (Gmail: app password). The integration **polls it itself at a configurable interval**
  (1, 5, 15, 30 or 60 minutes; default 15) and collects tracking numbers automatically —
  no external cron needed.
- **Sender allowlist** (default `@dhl.de`): only mails from allowed senders are evaluated —
  `noreply@dhl.de` = exact address, `@dhl.de` = entire domain (anti-spoofing tested)

## Installation
- Copy `custom_components/dhl_tracking/` to `/config/custom_components/` (e.g. via SMB), restart HA
- HA: Settings → Devices & Services → Add integration → "DHL Tracking"
- Config flow: DHL API key, optional comma-separated tracking numbers, IMAP access (host/port/user/pass/mailbox), mail interval + path to the tracking file

## Multiple entries / mailboxes
- Create a separate entry per mailbox: Settings → Devices & Services → Add integration → "DHL Tracking" (repeatable any number of times)
- Entries are automatically named `DHL Tracking (<user>@<host>)`; the same mailbox (user@host/mailbox) cannot be added twice
- **Configure a separate tracking file per entry** (e.g. `/config/dhl_tracking_numbers_2.json`) so the entries do not share the same numbers
- Entities and devices are separated per entry (unique IDs contain the entry ID) — identical tracking numbers in two entries do not collide

## Changing an existing entry
- HA: Settings → Devices & Services → **DHL Tracking** → **Configure**
- Enter tracking numbers directly, comma-separated; the API key alone cannot list account shipments
- Leave the API key and IMAP password blank to keep the stored values
- Clear the IMAP host to disable the mailbox scan
- Set mail polling to 1, 5, 15, 30 or 60 minutes
- After saving, HA automatically reloads the integration and creates the entities
- **Nested folders:** enter the full folder path (e.g. `INBOX.Benachrichtigungen.DHL-Weiterleitung`); the delimiter depends on the server (`.` or `/`)

## Checking mails manually
- With IMAP configured, the **"Mails jetzt prüfen"** (check mails now) button appears.
- The button ignores the interval once, reads unread mails and then immediately updates the DHL shipment data.
- Newly found shipments get their sensors and buttons without another reload.
- Errors are written to the HA log; a manual call aborts with an error message.

## Tracking number detection
- Only **unread** mails in the configured mailbox are read; processed mails are marked as read.
- The **sender allowlist** checks the actual From address first (default `@dhl.de`). **For forwarded mails:** if your own address appears as the sender instead of DHL, add it as well (e.g. `@dhl.de, user@example.org`).
- Subject and body (**plaintext and HTML**) are searched for patterns: `piececode=…`/`wc=…` from tracking links, `Sendungsnummer(n): …`, `JD…`/`JJD…`; fallback: long digit sequences (10–20 digits).

### Optional sender and recipient names from mails
- Suitable DHL shipping notifications can provide names from the greeting (`Hallo …,`) and the sender phrase (`Ihre … Sendung ist unterwegs`). Other mail layouts are ignored.
- Names are assigned only when the same mail yields exactly one unique tracking number. Mails with multiple numbers still add tracking numbers, but no party metadata.
- Only the name and source `imap mailwatch` are stored in the local tracking JSON. This feature does not store complete mails, tracking links, or addresses.
- Sensors `DHL Absender <nr>` and `DHL Empfänger <nr>` are created only when the corresponding name exists, including after a later scan. Without metadata, no party sensor is created.
- The same unread-only behavior applies: already read mails are not scanned again. To retry extraction, mark a suitable mail as unread and use the manual mail check.

## Data flow (everything inside the integration)
```
Manual numbers ─────────────────────────────────┐
DHL mail → IMAP mailbox → mailscan (configured interval, in HA) → /config/dhl_tracking_numbers.json
   → coordinator reads config + file → api-eu.dhl.com/track/shipments per number → sensors in HA
```

`tools/mailwatch.py` remains as a standalone CLI for dev/tests (`--config` points to an env file).

## Entities
- Button `Mails jetzt prüfen` (integration-wide, only with IMAP configuration) — manual fetch even while automation is paused
- Switch `DHL Automatischer Mailabruf` (only with IMAP configuration) — starts/stops scheduled fetching; the setting is preserved
- Sensor `DHL Letzte API-Abfrage` — time of the last actual DHL API poll (UTC)
- Binary sensor `DHL API-Abfrage erfolgreich` — ON for success, OFF for errors, neutral while idle (`status: idle`)
- Sensor `DHL Letzter Mailabruf` (only with IMAP configuration) — time of the last mail fetch (UTC)
- Binary sensor `DHL Mailabruf erfolgreich` (only with IMAP configuration) — result of the last fetch; neutral while automation is paused (`status: disabled`)

### Per tracking number
- Sensor `DHL Status <nr>` — German status text; attributes: statusCode, statusDetailed, events (top 10), product, weight, serviceUrl
- Sensor `DHL letzter Scan <nr>` — latest event (timestamp, description, location)
- Sensor `DHL Lieferzeitfenster <nr>` — formatted window from `estimatedDeliveryTimeFrame`, with raw values and remark as attributes; no additional API calls
- Conditional sensors `DHL Absender <nr>` and `DHL Empfänger <nr>` — names extracted from suitable mails, with `source: imap mailwatch`; only created when a name exists
- Binary sensor `DHL in Zustellung <nr>` — ON while out for delivery
- Button `Paket löschen <nr>` — removes the number from configuration/tracking file as well as all entities and the shipment device

The public Unified API does not provide sender or recipient names for Parcel DE shipments to recipients. Different details shown in the DHL app come from a different data scope and cannot be retrieved through this API. The business API is restricted to shipments belonging to the sender's own business customer account. The optional party sensors described above use suitable mail content only, not additional API data.

Delivered shipments remain visible for seven days with the final status **“Zugestellt”** and are not fetched again during that period. Afterwards they are hidden automatically; **“Paket löschen”** removes them immediately and completely.

## API limits and polling
- The interval is 10 minutes during an active delivery window, 30 minutes otherwise while out for delivery, and 60 minutes during normal operation. It is automatically extended for multiple shipments; scheduled polling is budgeted at 200 calls/day per entry.
- Requests using the same API key are at least 5 seconds apart. The counter and last request are stored in Home Assistant and shared by all entries using that key.
- The configured limit of 250 calls per UTC day is enforced per API key. HTTP 429 responses honor `Retry-After`.
- When no shipments need to be fetched, the API is not called. The API indicator switches to a neutral idle state instead of reporting an error.
- Live location and remaining delivery stops are not part of the official Unified API and are therefore not included.

## Notes
- **Update to 2.0.0:** entity unique IDs now contain the entry ID. Existing entities are
  therefore **recreated once** — old history and individual customizations (names, icons)
  are lost; the old, no longer needed entities can be removed in HA.
- Never commit secrets to the repo — API keys are stored locally in `/vibe/keys/`
- The Unified API does fuzzy matching for unknown numbers; the integration only accepts
  exact `id`/`pieceIds` matches (privacy)
- Live test: `DHL_API_KEY=<consumer key> python3 dev/test_tracking_unified.py`
- The old OAuth/inbox variant (config flow v1) is superseded; existing entries migrate
  automatically (`async_migrate_entry`)

## License
This project is licensed under the **Apache License 2.0** — see [LICENSE](LICENSE).
Copyright 2026 Momro
