from datetime import timedelta
import logging

DOMAIN = "dhl_tracking"
LOGGER = logging.getLogger(__package__)

# DHL Shipment Tracking - Unified API (DHL Developer Portal, App mit "Shipment Tracking - Unified")
# deckt auch DHL Paket DE ab (service "parcel-de")
TRACK_API_URL = "https://api-eu.dhl.com/track/shipments"

CONF_API_KEY = "api_key"
CONF_TRACKING_FILE = "tracking_file"
CONF_TRACKING_NUMBERS = "tracking_numbers"
CONF_RECIPIENT_POSTAL_CODE = "recipient_postal_code"
DEFAULT_TRACKING_FILE = "/config/dhl_tracking_numbers.json"

# IMAP-Postfach-Scan (Sendungsnummern aus DHL-Mails), optional — alles in der Integration
CONF_IMAP_HOST = "imap_host"
CONF_IMAP_PORT = "imap_port"
CONF_IMAP_USER = "imap_user"
CONF_IMAP_PASS = "imap_pass"
CONF_IMAP_MAILBOX = "imap_mailbox"
CONF_MAIL_SCAN_INTERVAL = "mail_scan_interval"
CONF_MAIL_SCAN_ENABLED = "mail_scan_enabled"
DEFAULT_MAIL_SCAN_ENABLED = True
DEFAULT_IMAP_PORT = 993
DEFAULT_IMAP_MAILBOX = "INBOX"
DEFAULT_MAIL_SCAN_INTERVAL = 15
MAIL_SCAN_INTERVAL_CHOICES = (1, 5, 15, 30, 60)
IMAP_CONF_KEYS = (CONF_IMAP_HOST, CONF_IMAP_PORT, CONF_IMAP_USER, CONF_IMAP_PASS, CONF_IMAP_MAILBOX)

# Absender-Allowlist für den IMAP-Scan (Komma-getrennt; '@dhl.de' = ganze Domain)
CONF_ALLOWED_SENDERS = "allowed_senders"
DEFAULT_ALLOWED_SENDERS = "@dhl.de"

UPDATE_INTERVAL_NORMAL = timedelta(minutes=60)
UPDATE_INTERVAL_DELIVERY = timedelta(minutes=30)
UPDATE_INTERVAL_DELIVERY_WINDOW = timedelta(minutes=10)
API_REQUEST_INTERVAL = timedelta(seconds=5)
API_DAILY_CALL_LIMIT = 250
API_POLLING_DAILY_BUDGET = 200
API_RATE_LIMITERS_KEY = f"{DOMAIN}_rate_limiters"
DELIVERED_RETENTION = timedelta(days=7)

STATUS_DELIVERED = "delivered"  # statusCode der Unified API (lowercase)
