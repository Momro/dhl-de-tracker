#!/usr/bin/env python3
"""
mailwatch.py — DHL-Sendungsnummern aus einem dedizierten Postfach einsammeln.

Idee: Im Hauptpostfach einen Filter einrichten, der DHL-Benachrichtigungen
(Sendungsankündigung, Packstation, Zustellhinweis ...) an ein eigenes Postfach
weiterleitet. Dieses Script pollt das Postfach per IMAP und extrahiert die
Sendungsnummern (piececode) aus den Mails.

Config (nicht im Chat pasten!): /vibe/keys/mail-imap.txt, chmod 600, Format:
    IMAP_HOST=imap.gmail.com
    IMAP_PORT=993
    MAIL_USER=postfach@example.com
    MAIL_PASS=<app-passwort>
    MAILBOX=INBOX
    OUT_FILE=/vibe/dhl-integration/tracking_numbers.json

Aufruf:
    python3 mailwatch.py --once          # einmalig (cron)
    python3 mailwatch.py --interval 300  # alle 5 Minuten dauerhaft
"""
import argparse
import imaplib
import json
import logging
import os
import re
import ssl
import sys
import time
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("mailwatch")

KEYS_FILE = "/vibe/keys/mail-imap.txt"

# Sendungsnummern-Muster (DHL Paket: meist 10-20 Ziffern, z. B. 00340434..., Express: JD.../JJD...)
RE_PIECECODE = re.compile(r"piececode=([A-Za-z0-9]{8,30})", re.IGNORECASE)
RE_WC = re.compile(r"[?&]wc=([A-Za-z0-9]{8,30})", re.IGNORECASE)
RE_SENDUNGSNUMMER = re.compile(r"Sendungsnummer[:\s]+([A-Za-z0-9]{8,30})", re.IGNORECASE)
RE_DIGITS = re.compile(r"\b(\d{10,20})\b")
RE_JD = re.compile(r"\b(JD\d{10,25}|JJD\d{10,25})\b", re.IGNORECASE)
RE_DHL_LINK = re.compile(r"https?://[^\s\"'<>]*dhl[^\s\"'<>]*sendungsverfolgung[^\s\"'<>]*", re.IGNORECASE)

DHL_SENDER_HINTS = ("dhl.de", "dhl.com", "deutschepost", "dhl paket", "packstation", "sendungsverfolgung")


def load_config(path: str = KEYS_FILE) -> dict:
    cfg = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    for req in ("IMAP_HOST", "MAIL_USER", "MAIL_PASS"):
        if req not in cfg:
            raise SystemExit(f"Config fehlt: {req} in {path}")
    cfg.setdefault("IMAP_PORT", "993")
    cfg.setdefault("MAILBOX", "INBOX")
    cfg.setdefault("OUT_FILE", "/vibe/dhl-integration/tracking_numbers.json")
    return cfg


def extract_tracking_numbers(subject: str, body: str) -> list:
    """Liefert Sendungsnummern aus einer Mail. Spezifische Muster zuerst
    (piececode > wc > 'Sendungsnummer:' > JD); nur wenn die nichts liefern,
    Fallback auf lange Ziffernfolgen (damit Kundennummern nicht als
    Sendungsnummer durchgehen, sobald ein piececode da ist)."""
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


def is_dhl_mail(from_addr: str, subject: str) -> bool:
    blob = f"{from_addr} {subject}".lower()
    return any(h in blob for h in DHL_SENDER_HINTS)


def fetch_new_numbers(cfg: dict) -> list:
    host, port = cfg["IMAP_HOST"], int(cfg["IMAP_PORT"])
    ctx = ssl.create_default_context()
    mail = imaplib.IMAP4_SSL(host, port, ssl_context=ctx)
    try:
        mail.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
        mail.select(cfg["MAILBOX"])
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
                    if part.get_content_type() == "text/plain":
                        try:
                            body += part.get_content()
                        except Exception:
                            pass
            else:
                try:
                    body = msg.get_content()
                except Exception:
                    body = str(msg.get_payload(decode=True) or "")
            if not is_dhl_mail(from_addr, subject):
                log.info("skip non-DHL mail %s: %s", mid.decode(), subject[:60])
                continue
            nums = extract_tracking_numbers(subject, body)
            if nums:
                log.info("mail %s (%s): gefunden %s", mid.decode(), subject[:60], nums)
                numbers.extend(nums)
            mail.store(mid, "+FLAGS", "\\Seen")
        return numbers
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def merge_into_json(out_file: str, numbers: list) -> dict:
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    data = {"updated": None, "shipments": {}}
    if os.path.exists(out_file):
        try:
            with open(out_file) as f:
                data = json.load(f)
        except Exception:
            log.warning("OUT_FILE kaputt, starte neu: %s", out_file)
    now = datetime.now(timezone.utc).isoformat()
    added = 0
    for n in numbers:
        if n not in data["shipments"]:
            data["shipments"][n] = {"first_seen": now, "last_status": None}
            added += 1
    data["updated"] = now
    tmp = out_file + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, out_file)
    log.info("geschrieben: %s (%d neu, %d gesamt)", out_file, added, len(data["shipments"]))
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="einmalig laufen (für cron)")
    ap.add_argument("--interval", type=int, default=0, help="Sekunden zwischen Läufen (0 = nur --once)")
    ap.add_argument("--config", default=KEYS_FILE)
    args = ap.parse_args()
    cfg = load_config(args.config)
    while True:
        try:
            nums = fetch_new_numbers(cfg)
            if nums:
                merge_into_json(cfg["OUT_FILE"], nums)
            elif args.once:
                log.info("keine neuen Nummern")
        except Exception as e:
            log.error("Fehler: %s", e)
        if args.once or args.interval <= 0:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
