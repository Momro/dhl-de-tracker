"""IMAP-Scan nach DHL-Sendungsnummern — nur stdlib, läuft in HA im Executor-Thread.

Wird vom DataUpdateCoordinator zyklisch im konfigurierten Intervall aufgerufen (Default 15 Min):
neue DHL-Mails im Postfach werden gelesen, Sendungsnummern extrahiert und in
die Tracking-JSON-Datei gemerged (gleiche Datei, die auch tools/mailwatch.py nutzt).
"""
import imaplib
import json
import logging
import os
import re
import ssl
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr

log = logging.getLogger(__name__)

# Sendungsnummern-Muster (piececode > wc > 'Sendungsnummer:' > JD); Fallback lange Ziffern
RE_PIECECODE = re.compile(r"piececode=([A-Za-z0-9]{8,30})", re.IGNORECASE)
RE_WC = re.compile(r"[?&]wc=([A-Za-z0-9]{8,30})", re.IGNORECASE)
RE_SENDUNGSNUMMER = re.compile(
    r"Sendungsnummer(?:\(n\))?(?:[:\s]|<[^>]+>)+([A-Za-z0-9]{8,30})", re.IGNORECASE
)
RE_DIGITS = re.compile(r"\b(\d{10,20})\b")
RE_JD = re.compile(r"\b(JD\d{10,25}|JJD\d{10,25})\b", re.IGNORECASE)

DHL_SENDER_HINTS = ("dhl.de", "dhl.com", "deutschepost", "dhl paket", "packstation", "sendungsverfolgung")


def extract_tracking_numbers(subject: str, body: str) -> list:
    """Sendungsnummern aus einer Mail. Spezifische Muster zuerst; Fallback auf lange
    Ziffernfolgen nur, wenn nichts Spezifischeres gefunden wurde (Kundennummern!)."""
    text = f"{subject}\n{body}"
    found = []
    for rx in (RE_PIECECODE, RE_WC, RE_SENDUNGSNUMMER, RE_JD):
        for m in rx.finditer(text):
            num = m.group(1).strip().rstrip(".,;")
            if num and num not in found:
                found.append(num)
    if not found:
        for m in RE_DIGITS.finditer(text):
            num = m.group(1)
            if num not in found:
                found.append(num)
    return found


def is_dhl_mail(from_addr: str, subject: str, allowed_senders: list | None = None) -> bool:
    """Absender-Prüfung. Ist eine Allowlist gesetzt, zählt NUR die echte Absender-Adresse:
    '@dhl.de' matcht die ganze Domain, 'noreply@dhl.de' nur diese exakte Adresse.
    Ohne Allowlist Fallback auf die alte Heuristik (Absender + Betreff)."""
    if allowed_senders:
        real = parseaddr(from_addr)[1].lower()
        for a in allowed_senders:
            a = a.strip().lower()
            if not a:
                continue
            if a.startswith("@"):
                if real.endswith(a):
                    return True
            elif real == a:
                return True
        return False
    blob = f"{from_addr} {subject}".lower()
    return any(h in blob for h in DHL_SENDER_HINTS)


def _select_mailbox(mail: imaplib.IMAP4, mailbox: str) -> None:
    """Wählt das Postfach aus und prüft das Ergebnis.

    Bisher wurde der SELECT-Rückgabewert ignoriert: Schlug er fehl, blieb die
    Verbindung im AUTH-Zustand und SEARCH scheiterte kryptisch mit
    'command SEARCH illegal in state AUTH'. Bei Misserfolg werden gängige
    Varianten (INBOX/<name>, INBOX.<name>) probiert; klappt nichts, wirft der
    Fehler die auf dem Server verfügbaren Ordner aus.
    """
    candidates = [mailbox]
    if " " in mailbox:
        candidates.append(f'"{mailbox}"')
    if not mailbox.upper().startswith("INBOX"):
        candidates += [f"INBOX/{mailbox}", f"INBOX.{mailbox}"]
    failures = []
    for name in dict.fromkeys(candidates):
        typ, _data = mail.select(name)
        if typ == "OK":
            if name != mailbox:
                log.info("Postfach '%s' wurde als '%s' geöffnet", mailbox, name)
            return
        failures.append(f"{name}: {typ}")
    available = []
    typ, data = mail.list()
    if typ == "OK":
        for line in data or []:
            text = line.decode(errors="replace") if isinstance(line, bytes) else str(line)
            available.append(text.rsplit(" ", 1)[-1].strip('"'))
    raise RuntimeError(
        f"Postfach '{mailbox}' konnte nicht geöffnet werden ({', '.join(failures)}). "
        f"Bitte den vollständigen Pfad angeben (z. B. 'INBOX/Unterordner/Name'). "
        f"Verfügbare Ordner: {', '.join(available) or 'unbekannt'}"
    )


def fetch_new_numbers(cfg: dict, mark_seen: bool = True, allowed_senders: list | None = None) -> list:
    """Liest UNSEEN-Mails aus dem Postfach und liefert neue DHL-Sendungsnummern.

    cfg: {IMAP_HOST, IMAP_PORT, MAIL_USER, MAIL_PASS, MAILBOX}
    allowed_senders: Absender-Allowlist (siehe is_dhl_mail); None = alte Heuristik.
    """
    host, port = cfg["IMAP_HOST"], int(cfg.get("IMAP_PORT", 993))
    mailbox = cfg.get("MAILBOX", "INBOX")
    ctx = ssl.create_default_context()
    mail = imaplib.IMAP4_SSL(host, port, ssl_context=ctx)
    try:
        mail.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
        _select_mailbox(mail, mailbox)
        typ, data = mail.search(None, "UNSEEN")
        if typ != "OK":
            log.error("IMAP SEARCH failed: %s", typ)
            return []
        ids = data[0].split()
        log.info("UNSEEN mails: %d", len(ids))
        numbers = []
        for mid in ids:
            typ, msg_data = mail.fetch(mid, "(RFC822)")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            msg = BytesParser(policy=policy.default).parsebytes(msg_data[0][1])
            subject = str(msg.get("Subject", ""))
            from_addr = str(msg.get("From", ""))
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() in ("text/plain", "text/html"):
                        try:
                            body += part.get_content()
                        except Exception:
                            pass
            else:
                try:
                    body = msg.get_content()
                except Exception:
                    body = str(msg.get_payload(decode=True) or "")
            if not is_dhl_mail(from_addr, subject, allowed_senders):
                log.info("skip non-DHL mail %s: %s", mid.decode(), subject[:60])
                continue
            nums = extract_tracking_numbers(subject, body)
            if nums:
                log.info("mail %s (%s): gefunden %s", mid.decode(), subject[:60], nums)
                numbers.extend(nums)
            if mark_seen:
                mail.store(mid, "+FLAGS", "\\Seen")
        return numbers
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def merge_into_json(out_file: str, numbers: list) -> int:
    """Merged neue Nummern in die Tracking-Datei. Liefert Anzahl neuer Einträge."""
    os.makedirs(os.path.dirname(out_file) or ".", exist_ok=True)
    data = {"updated": None, "shipments": {}}
    if os.path.exists(out_file):
        try:
            with open(out_file, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            log.warning("OUT_FILE kaputt, starte neu: %s", out_file)
    now = datetime.now(timezone.utc).isoformat()
    added = 0
    for n in numbers:
        if n not in data["shipments"]:
            data["shipments"][n] = {"first_seen": now, "source": "imap mailwatch", "last_status": None}
            added += 1
    data["updated"] = now
    tmp = out_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, out_file)
    log.info("geschrieben: %s (%d neu, %d gesamt)", out_file, added, len(data["shipments"]))
    return added
