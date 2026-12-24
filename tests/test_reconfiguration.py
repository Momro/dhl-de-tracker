import asyncio
import importlib
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "_dhl_tracking_test"
UNDEFINED = object()


class Field:
    def __init__(self, key, default=UNDEFINED):
        self.key = key
        self.default = default


class Required(Field):
    pass


class Optional(Field):
    pass


class Schema:
    def __init__(self, fields):
        self.fields = fields


class Flow:
    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}


class AbortFlow(Exception):
    pass


class ConfigFlow(Flow):
    existing_unique_ids = set()

    def __init_subclass__(cls, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self):
        if getattr(self, "unique_id", None) in self.existing_unique_ids:
            raise AbortFlow("already_configured")


class OptionsFlow(Flow):
    pass


class DataUpdateCoordinator:
    def __init__(self, hass, logger, name=None, update_interval=None):
        self.hass = hass
        self.name = name
        self.update_interval = update_interval
        self.data = {}
        self._listeners = []

    def async_add_listener(self, listener):
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def async_request_refresh(self):
        self.data = await self._async_update_data()
        for listener in list(self._listeners):
            listener()

    async def async_refresh(self):
        await self.async_request_refresh()

    def async_set_updated_data(self, data):
        self.data = data
        for listener in list(self._listeners):
            listener()

    def async_update_listeners(self):
        for listener in list(self._listeners):
            listener()


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


class ButtonEntity:
    pass


class SwitchEntity:
    pass


class SensorEntity:
    pass


class SensorDeviceClass:
    TIMESTAMP = "timestamp"


class BinarySensorEntity:
    pass


voluptuous = types.ModuleType("voluptuous")
voluptuous.Required = Required
voluptuous.Optional = Optional
voluptuous.Schema = Schema
voluptuous.All = lambda *validators: validators
voluptuous.Coerce = lambda type_: type_
voluptuous.In = lambda choices: choices
sys.modules["voluptuous"] = voluptuous

config_entries = types.ModuleType("homeassistant.config_entries")
config_entries.ConfigFlow = ConfigFlow
config_entries.OptionsFlow = OptionsFlow
config_entries.ConfigEntry = type("ConfigEntry", (), {})
core = types.ModuleType("homeassistant.core")
core.callback = lambda function: function
core.HomeAssistant = object
homeassistant = types.ModuleType("homeassistant")
homeassistant.config_entries = config_entries
helpers = types.ModuleType("homeassistant.helpers")
update_coordinator = types.ModuleType("homeassistant.helpers.update_coordinator")
update_coordinator.DataUpdateCoordinator = DataUpdateCoordinator
update_coordinator.CoordinatorEntity = CoordinatorEntity
update_coordinator.UpdateFailed = type("UpdateFailed", (Exception,), {})
exceptions = types.ModuleType("homeassistant.exceptions")
exceptions.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
event = types.ModuleType("homeassistant.helpers.event")
event.async_track_time_interval = Mock()
entity_platform = types.ModuleType("homeassistant.helpers.entity_platform")
entity_platform.AddEntitiesCallback = object
device_registry = types.ModuleType("homeassistant.helpers.device_registry")
device_registry.async_get = Mock()
entity_registry = types.ModuleType("homeassistant.helpers.entity_registry")
entity_registry.async_get = Mock()
entity_registry.async_entries_for_config_entry = Mock()
helpers.device_registry = device_registry
helpers.entity_registry = entity_registry
components = types.ModuleType("homeassistant.components")
button_component = types.ModuleType("homeassistant.components.button")
button_component.ButtonEntity = ButtonEntity
switch_component = types.ModuleType("homeassistant.components.switch")
switch_component.SwitchEntity = SwitchEntity
sensor_component = types.ModuleType("homeassistant.components.sensor")
sensor_component.SensorEntity = SensorEntity
sensor_component.SensorDeviceClass = SensorDeviceClass
binary_sensor_component = types.ModuleType("homeassistant.components.binary_sensor")
binary_sensor_component.BinarySensorEntity = BinarySensorEntity
ha_const = types.ModuleType("homeassistant.const")
ha_const.Platform = type("Platform", (), {
    "SENSOR": "sensor",
    "BINARY_SENSOR": "binary_sensor",
    "BUTTON": "button",
    "SWITCH": "switch",
})
aiohttp_client = types.ModuleType("homeassistant.helpers.aiohttp_client")
aiohttp_client.async_get_clientsession = Mock(return_value=object())
ha_typing = types.ModuleType("homeassistant.helpers.typing")
ha_typing.ConfigType = dict
selector = types.ModuleType("homeassistant.helpers.selector")


class TextSelector:
    def __init__(self, config=None):
        self.config = config


class TextSelectorConfig:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class TextSelectorType:
    TEXT = "text"
    PASSWORD = "password"


selector.TextSelector = TextSelector
selector.TextSelectorConfig = TextSelectorConfig
selector.TextSelectorType = TextSelectorType


class SelectSelector:
    def __init__(self, config=None):
        self.config = config


class SelectSelectorConfig:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class SelectSelectorMode:
    LIST = "list"
    DROPDOWN = "dropdown"


selector.SelectSelector = SelectSelector
selector.SelectSelectorConfig = SelectSelectorConfig
selector.SelectSelectorMode = SelectSelectorMode
helpers.selector = selector

aiohttp = types.ModuleType("aiohttp")
aiohttp.ClientSession = object


class ClientTimeout:
    def __init__(self, total):
        self.total = total


aiohttp.ClientTimeout = ClientTimeout
sys.modules["aiohttp"] = aiohttp

storage = types.ModuleType("homeassistant.helpers.storage")


class Store:
    def __init__(self, hass, version, key):
        self.hass = hass
        self.version = version
        self.key = key
        self.data = None

    async def async_load(self):
        return self.data

    async def async_save(self, data):
        self.data = data


storage.Store = Store
helpers.storage = storage

util = types.ModuleType("homeassistant.util")
dt_util = types.ModuleType("homeassistant.util.dt")


def _parse_datetime(value):
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


dt_util.parse_datetime = _parse_datetime
dt_util.get_default_time_zone = lambda: timezone.utc
dt_util.as_local = lambda value: value.astimezone(timezone.utc)
util.dt = dt_util
homeassistant.util = util

sys.modules.update({
    "homeassistant": homeassistant,
    "homeassistant.config_entries": config_entries,
    "homeassistant.core": core,
    "homeassistant.const": ha_const,
    "homeassistant.exceptions": exceptions,
    "homeassistant.helpers": helpers,
    "homeassistant.helpers.aiohttp_client": aiohttp_client,
    "homeassistant.helpers.storage": storage,
    "homeassistant.helpers.typing": ha_typing,
    "homeassistant.helpers.selector": selector,
    "homeassistant.util": util,
    "homeassistant.util.dt": dt_util,
    "homeassistant.helpers.event": event,
    "homeassistant.helpers.entity_platform": entity_platform,
    "homeassistant.helpers.device_registry": device_registry,
    "homeassistant.helpers.entity_registry": entity_registry,
    "homeassistant.helpers.update_coordinator": update_coordinator,
    "homeassistant.components": components,
    "homeassistant.components.button": button_component,
    "homeassistant.components.switch": switch_component,
    "homeassistant.components.sensor": sensor_component,
    "homeassistant.components.binary_sensor": binary_sensor_component,
})

package = types.ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package
const = importlib.import_module(f"{PACKAGE}.const")
config_flow = importlib.import_module(f"{PACKAGE}.config_flow")

api = types.ModuleType(f"{PACKAGE}.api")
api.DHLTrackingApi = type("DHLTrackingApi", (), {})
api.DHLTrackingAuthError = type("DHLTrackingAuthError", (Exception,), {})


class ApiRateLimitError(Exception):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


api.DHLTrackingRateLimitError = ApiRateLimitError
api.DHLTrackingApiRateLimiter = Mock()
sys.modules[f"{PACKAGE}.api"] = api
mailscan = types.ModuleType(f"{PACKAGE}.mailscan")
mailscan.fetch_new_numbers = Mock()
mailscan.fetch_new_shipments = Mock()
mailscan.merge_into_json = Mock()
sys.modules[f"{PACKAGE}.mailscan"] = mailscan
coordinator = importlib.import_module(f"{PACKAGE}.coordinator")
entity_helpers = importlib.import_module(f"{PACKAGE}.entity_helpers")
delivery_window = importlib.import_module(f"{PACKAGE}.delivery_window")
sensor = importlib.import_module(f"{PACKAGE}.sensor")
binary_sensor = importlib.import_module(f"{PACKAGE}.binary_sensor")
button = importlib.import_module(f"{PACKAGE}.button")
switch_platform = importlib.import_module(f"{PACKAGE}.switch")
real_api_spec = importlib.util.spec_from_file_location(
    f"{PACKAGE}.real_api", ROOT / "api.py"
)
real_api = importlib.util.module_from_spec(real_api_spec)
sys.modules[f"{PACKAGE}.real_api"] = real_api
real_api_spec.loader.exec_module(real_api)
setup_spec = importlib.util.spec_from_file_location(PACKAGE, ROOT / "__init__.py")
setup = importlib.util.module_from_spec(setup_spec)
sys.modules[PACKAGE] = setup
setup_spec.loader.exec_module(setup)

mailscan_spec = importlib.util.spec_from_file_location("dhl_mailscan_real", ROOT / "mailscan.py")
real_mailscan = importlib.util.module_from_spec(mailscan_spec)
mailscan_spec.loader.exec_module(real_mailscan)


class TrackingNumberTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_numbers(self):
        self.assertEqual(
            config_flow._tracking_numbers(" 123, 456,123, , 789 "),
            ["123", "456", "789"],
        )
        self.assertEqual(config_flow._tracking_numbers(""), [])

    def test_legacy_postal_code_is_not_in_schema_or_saved_input(self):
        fields = {field.key for field in config_flow._config_schema().fields}
        data = config_flow._data_from_input({
            const.CONF_API_KEY: "api-key",
            const.CONF_RECIPIENT_POSTAL_CODE: "12345",
        })

        self.assertNotIn(const.CONF_RECIPIENT_POSTAL_CODE, fields)
        self.assertNotIn(const.CONF_RECIPIENT_POSTAL_CODE, data)

    def test_options_input_preserves_secrets(self):
        current = {
            const.CONF_API_KEY: "old-api-key",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "user",
            const.CONF_IMAP_PASS: "old-password",
            const.CONF_IMAP_MAILBOX: "INBOX",
            const.CONF_MAIL_SCAN_ENABLED: False,
        }
        data = config_flow._data_from_input({
            const.CONF_API_KEY: "",
            const.CONF_TRACKING_FILE: "/config/tracking.json",
            const.CONF_TRACKING_NUMBERS: "123, 456",
            const.CONF_ALLOWED_SENDERS: "@dhl.de",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "user",
            const.CONF_IMAP_PASS: "",
            const.CONF_IMAP_MAILBOX: "INBOX",
        }, current)
        self.assertEqual(data[const.CONF_API_KEY], "old-api-key")
        self.assertEqual(data[const.CONF_IMAP_PASS], "old-password")
        self.assertEqual(data[const.CONF_TRACKING_NUMBERS], ["123", "456"])
        self.assertFalse(data[const.CONF_MAIL_SCAN_ENABLED])

    def test_empty_imap_host_removes_mailbox_configuration(self):
        current = {
            const.CONF_API_KEY: "api-key",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "user",
            const.CONF_IMAP_PASS: "password",
            const.CONF_IMAP_MAILBOX: "INBOX",
        }
        data = config_flow._data_from_input({
            const.CONF_API_KEY: "",
            const.CONF_IMAP_HOST: "",
        }, current)
        for key in const.IMAP_CONF_KEYS:
            self.assertNotIn(key, data)

    def test_validation_errors(self):
        self.assertEqual(
            config_flow._validation_error({const.CONF_API_KEY: ""}),
            "api_key_required",
        )
        self.assertEqual(
            config_flow._validation_error({
                const.CONF_API_KEY: "api-key",
                const.CONF_IMAP_HOST: "imap.example.org",
                const.CONF_IMAP_USER: "user",
                const.CONF_IMAP_PASS: "",
            }),
            "imap_incomplete",
        )

    def test_mail_scan_interval_defaults_and_validates(self):
        data = config_flow._data_from_input({const.CONF_API_KEY: "api-key"}, {})
        self.assertEqual(data[const.CONF_MAIL_SCAN_INTERVAL], 15)
        self.assertTrue(data[const.CONF_MAIL_SCAN_ENABLED])
        data = config_flow._data_from_input({
            const.CONF_API_KEY: "api-key",
            const.CONF_MAIL_SCAN_INTERVAL: "5",
        }, {})
        self.assertEqual(data[const.CONF_MAIL_SCAN_INTERVAL], 5)
        self.assertIsNone(config_flow._validation_error(data))
        data[const.CONF_MAIL_SCAN_INTERVAL] = 2
        self.assertEqual(
            config_flow._validation_error(data),
            "invalid_mail_scan_interval",
        )


class ConfigFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        ConfigFlow.existing_unique_ids = set()

    def tearDown(self):
        ConfigFlow.existing_unique_ids = set()

    def make_input(self, overrides=None):
        user_input = {
            const.CONF_API_KEY: "api-key",
            const.CONF_TRACKING_FILE: "/config/tracking.json",
            const.CONF_TRACKING_NUMBERS: "",
            const.CONF_ALLOWED_SENDERS: "@dhl.de",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "User",
            const.CONF_IMAP_PASS: "password",
            const.CONF_IMAP_MAILBOX: "INBOX",
            const.CONF_MAIL_SCAN_INTERVAL: 15,
        }
        user_input.update(overrides or {})
        return user_input

    async def test_first_entry_uses_mailbox_unique_id_and_title(self):
        flow = config_flow.DHLTrackingConfigFlow()
        result = await flow.async_step_user(self.make_input())
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(flow.unique_id, "user@imap.example.org/INBOX")
        self.assertEqual(result["title"], "DHL Tracking (user@imap.example.org)")

    async def test_second_mailbox_entry_is_allowed(self):
        ConfigFlow.existing_unique_ids = {"other@imap.example.org/INBOX"}
        flow = config_flow.DHLTrackingConfigFlow()
        result = await flow.async_step_user(self.make_input())
        self.assertEqual(result["type"], "create_entry")

    async def test_same_mailbox_twice_aborts(self):
        ConfigFlow.existing_unique_ids = {"user@imap.example.org/INBOX"}
        flow = config_flow.DHLTrackingConfigFlow()
        with self.assertRaises(AbortFlow):
            await flow.async_step_user(self.make_input())

    async def test_entry_without_imap_has_no_unique_id(self):
        flow = config_flow.DHLTrackingConfigFlow()
        result = await flow.async_step_user(self.make_input({
            const.CONF_IMAP_HOST: "",
            const.CONF_IMAP_USER: "",
            const.CONF_IMAP_PASS: "",
        }))
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["title"], "DHL Tracking")
        self.assertIsNone(getattr(flow, "unique_id", None))

    async def test_title_includes_non_default_mailbox(self):
        flow = config_flow.DHLTrackingConfigFlow()
        result = await flow.async_step_user(self.make_input({
            const.CONF_IMAP_MAILBOX: "DHL",
        }))
        self.assertEqual(flow.unique_id, "user@imap.example.org/DHL")
        self.assertEqual(result["title"], "DHL Tracking (user@imap.example.org/DHL)")


class FakeIMAP:
    def __init__(self, select_results, list_lines=None):
        self.select_results = select_results
        self.list_lines = list_lines or []
        self.select_calls = []
        self.searched = False

    def login(self, user, password):
        return "OK", []

    def select(self, name):
        self.select_calls.append(name)
        return self.select_results.get(name, ("NO", [b"unknown folder"]))

    def list(self):
        return "OK", self.list_lines

    def search(self, charset, *criteria):
        self.searched = True
        return "OK", [b""]

    def logout(self):
        return "OK", []


class MailscanSelectTests(unittest.TestCase):
    def test_direct_select_works(self):
        mail = FakeIMAP({"INBOX": ("OK", [b"0"])})
        real_mailscan._select_mailbox(mail, "INBOX")
        self.assertEqual(mail.select_calls, ["INBOX"])

    def test_fallback_to_inbox_subfolder(self):
        mail = FakeIMAP({"INBOX/DHL-Weiterleitung": ("OK", [b"3"])})
        real_mailscan._select_mailbox(mail, "DHL-Weiterleitung")
        self.assertEqual(
            mail.select_calls, ["DHL-Weiterleitung", "INBOX/DHL-Weiterleitung"]
        )

    def test_failed_select_lists_available_folders(self):
        mail = FakeIMAP(
            {},
            list_lines=[
                b'(\\HasNoChildren) "/" "INBOX"',
                b'(\\HasNoChildren) "/" "INBOX/DHL-Weiterleitung"',
            ],
        )
        with self.assertRaises(RuntimeError) as ctx:
            real_mailscan._select_mailbox(mail, "DHL-Weiterleitung")
        message = str(ctx.exception)
        self.assertIn("Postfach 'DHL-Weiterleitung'", message)
        self.assertIn("vollständigen Pfad", message)
        self.assertIn("INBOX/DHL-Weiterleitung", message)

    def test_fetch_raises_helpful_error_before_search(self):
        mail = FakeIMAP(
            {},
            list_lines=[b'(\\HasNoChildren) "/" "INBOX"'],
        )
        cfg = {
            "IMAP_HOST": "imap.example.org",
            "IMAP_PORT": 993,
            "MAIL_USER": "user",
            "MAIL_PASS": "pass",
            "MAILBOX": "DHL-Weiterleitung",
        }
        with patch.object(
            real_mailscan, "imaplib", types.SimpleNamespace(IMAP4_SSL=Mock(return_value=mail))
        ):
            with self.assertRaises(RuntimeError) as ctx:
                real_mailscan.fetch_new_numbers(cfg)
        self.assertIn("Verfügbare Ordner", str(ctx.exception))
        self.assertFalse(mail.searched)

    def test_fetch_happy_path_without_mails(self):
        mail = FakeIMAP({"INBOX": ("OK", [b"0"])})
        cfg = {
            "IMAP_HOST": "imap.example.org",
            "IMAP_PORT": 993,
            "MAIL_USER": "user",
            "MAIL_PASS": "pass",
            "MAILBOX": "INBOX",
        }
        with patch.object(
            real_mailscan, "imaplib", types.SimpleNamespace(IMAP4_SSL=Mock(return_value=mail))
        ):
            self.assertEqual(real_mailscan.fetch_new_numbers(cfg), [])
        self.assertTrue(mail.searched)


class FakeIMAPWithMail(FakeIMAP):
    def __init__(self, message_bytes):
        super().__init__({"INBOX": ("OK", [b"1"])})
        self.message_bytes = message_bytes

    def search(self, charset, *criteria):
        self.searched = True
        return "OK", [b"1"]

    def fetch(self, mid, query):
        return "OK", [(b"1", self.message_bytes)]

    def store(self, mid, flags, value):
        return "OK", []


class ExtractTrackingNumbersTests(unittest.TestCase):
    def test_sendungsnummer_label_with_parenthesized_n(self):
        found = real_mailscan.extract_tracking_numbers(
            "Einlieferungsbeleg", "Sendungsnummer(n):\n238062292509"
        )
        self.assertEqual(found, ["238062292509"])

    def test_html_label_with_tags_between_label_and_number(self):
        html = (
            "<td>Sendungsnummer(n):</td><td>"
            '<a href="https://www.dhl.de/verfolgen?piececode=238062292509">238062292509</a>'
            "</td>"
        )
        found = real_mailscan.extract_tracking_numbers("Einlieferungsbeleg", html)
        self.assertIn("238062292509", found)

    def test_html_only_mail_yields_numbers(self):
        msg = EmailMessage()
        msg["Subject"] = "Einlieferungsbeleg: Ihr Versand an der Packstation"
        msg["From"] = "DHL Packstation <packstation@dhl.de>"
        msg.add_alternative(
            "<html><body>Ihre Versandinformationen "
            "Sendungsnummer(n): "
            '<a href="https://www.dhl.de/verfolgen?piececode=238062292509">238062292509</a>'
            "</body></html>",
            subtype="html",
        )
        self.assertTrue(msg.is_multipart())
        mail = FakeIMAPWithMail(msg.as_bytes())
        cfg = {
            "IMAP_HOST": "imap.example.org",
            "IMAP_PORT": 993,
            "MAIL_USER": "user",
            "MAIL_PASS": "pass",
            "MAILBOX": "INBOX",
        }
        with patch.object(
            real_mailscan, "imaplib", types.SimpleNamespace(IMAP4_SSL=Mock(return_value=mail))
        ):
            numbers = real_mailscan.fetch_new_numbers(cfg, allowed_senders=["@dhl.de"])
        self.assertIn("238062292509", numbers)


class MailMetadataTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {
            "IMAP_HOST": "imap.example.org",
            "IMAP_PORT": 993,
            "MAIL_USER": "user",
            "MAIL_PASS": "pass",
            "MAILBOX": "INBOX",
        }

    def fetch_shipments(self, msg):
        mail = FakeIMAPWithMail(msg.as_bytes())
        with patch.object(
            real_mailscan,
            "imaplib",
            types.SimpleNamespace(IMAP4_SSL=Mock(return_value=mail)),
        ):
            shipments = real_mailscan.fetch_new_shipments(
                self.cfg, allowed_senders=["@dhl.de"]
            )
        return shipments, mail

    def test_extracts_party_metadata_from_html(self):
        html = (
            "<style>Hallo Falsche Person,</style>"
            "<p>Hallo Max Mustermann,</p>"
            "<p>Ihre <strong>Beispiel Shop GmbH</strong> "
            "Sendung ist unterwegs</p>"
        )

        self.assertEqual(real_mailscan.extract_party_metadata(html), {
            "sender": {
                "name": "Beispiel Shop GmbH",
                "source": "imap mailwatch",
            },
            "receiver": {
                "name": "Max Mustermann",
                "source": "imap mailwatch",
            },
        })

    def test_extracts_party_metadata_from_plain_text(self):
        metadata = real_mailscan.extract_party_metadata(
            "Hallo Erika Beispiel,\nIhre **Musterfirma** Sendung ist unterwegs"
        )

        self.assertEqual(metadata["sender"]["name"], "Musterfirma")
        self.assertEqual(metadata["receiver"]["name"], "Erika Beispiel")

    def test_no_party_pattern_returns_empty_metadata(self):
        self.assertEqual(
            real_mailscan.extract_party_metadata("Ihre Sendung ist unterwegs"),
            {},
        )

    def test_single_number_mail_includes_party_metadata(self):
        msg = EmailMessage()
        msg["Subject"] = "Sendungsinformation"
        msg["From"] = "DHL <noreply@dhl.de>"
        msg.set_content("Sendungsnummer: 000000000001")
        msg.add_alternative(
            "<p>Hallo Max Mustermann,</p>"
            "<p>Ihre <strong>Beispiel Shop GmbH</strong> "
            "Sendung ist unterwegs</p>"
            '<a href="https://example.invalid/track?piececode=000000000001">Track</a>'
            '<a href="https://example.invalid/track?piececode=000000000001">Repeat</a>',
            subtype="html",
        )

        shipments, mail = self.fetch_shipments(msg)

        self.assertEqual(shipments, [{
            "number": "000000000001",
            "sender": {
                "name": "Beispiel Shop GmbH",
                "source": "imap mailwatch",
            },
            "receiver": {
                "name": "Max Mustermann",
                "source": "imap mailwatch",
            },
        }])
        self.assertTrue(mail.searched)

    def test_multiple_number_mail_excludes_party_metadata(self):
        msg = EmailMessage()
        msg["Subject"] = "Sendungsinformationen"
        msg["From"] = "DHL <noreply@dhl.de>"
        msg.set_content(
            "Sendungsnummer: 000000000001\nSendungsnummer: 000000000002"
        )
        msg.add_alternative(
            "<p>Hallo Max Mustermann,</p>"
            "<p>Ihre Beispiel Shop GmbH Sendung ist unterwegs</p>",
            subtype="html",
        )

        shipments, _mail = self.fetch_shipments(msg)

        self.assertEqual(shipments, [
            {"number": "000000000001"},
            {"number": "000000000002"},
        ])

    def test_fetch_new_numbers_compatibility_wrapper(self):
        with patch.object(
            real_mailscan,
            "fetch_new_shipments",
            return_value=[{
                "number": "000000000001",
                "sender": {"name": "Beispiel Shop GmbH"},
            }],
        ):
            self.assertEqual(
                real_mailscan.fetch_new_numbers(self.cfg),
                ["000000000001"],
            )

    def test_merge_counts_new_and_changed_shipments(self):
        with tempfile.TemporaryDirectory() as directory:
            tracking_file = Path(directory) / "tracking.json"
            number = "000000000001"
            item = {
                "number": number,
                "sender": {
                    "name": "**Beispiel Shop GmbH**",
                    "source": "imap mailwatch",
                    "extra": "discard",
                },
                "receiver": {
                    "name": "Max Mustermann",
                    "source": "imap mailwatch",
                },
                "body": "discard",
            }

            self.assertEqual(
                real_mailscan.merge_into_json(str(tracking_file), [number]),
                1,
            )
            self.assertEqual(
                real_mailscan.merge_into_json(str(tracking_file), [item]),
                1,
            )
            self.assertEqual(
                real_mailscan.merge_into_json(str(tracking_file), [item]),
                0,
            )

            stored = json.loads(tracking_file.read_text(encoding="utf-8"))
            entry = stored["shipments"][number]
            self.assertEqual(entry["sender"], {
                "name": "Beispiel Shop GmbH",
                "source": "imap mailwatch",
            })
            self.assertEqual(entry["receiver"], item["receiver"])
            self.assertNotIn("number", entry)
            self.assertNotIn("body", entry)


class MailIntervalFieldTests(unittest.TestCase):
    def _interval_field(self, current):
        schema = config_flow._config_schema(current)
        fields = {f.key: (f, v) for f, v in schema.fields.items()}
        return fields[const.CONF_MAIL_SCAN_INTERVAL]

    def test_saved_interval_is_preselected(self):
        marker, select = self._interval_field({const.CONF_MAIL_SCAN_INTERVAL: 30})
        self.assertIsInstance(select, selector.SelectSelector)
        options = select.config.kwargs["options"]
        self.assertEqual(options, ["1", "5", "15", "30", "60"])
        self.assertEqual(marker.default, "30")
        self.assertIn(marker.default, options)

    def test_default_interval_is_preselected_for_new_entries(self):
        marker, select = self._interval_field(None)
        self.assertEqual(marker.default, "15")
        self.assertIn(marker.default, select.config.kwargs["options"])


class PasswordFieldTests(unittest.TestCase):
    def test_imap_password_uses_masked_selector(self):
        for current in (None, {const.CONF_API_KEY: "key"}):
            schema = config_flow._config_schema(current)
            validators = {
                field.key: validator for field, validator in schema.fields.items()
            }
            field = validators[const.CONF_IMAP_PASS]
            self.assertIsInstance(field, selector.TextSelector)
            self.assertEqual(
                field.config.kwargs["type"], selector.TextSelectorType.PASSWORD
            )


class TranslationTests(unittest.TestCase):
    def test_mailbox_labels_are_short_and_legacy_postal_code_field_is_removed(self):
        for filename in ("strings.json", "translations/de.json", "translations/en.json"):
            with self.subTest(filename=filename):
                data = json.loads((ROOT / filename).read_text(encoding="utf-8"))
                steps = (
                    data["config"]["step"]["user"],
                    data["options"]["step"]["init"],
                )
                for step in steps:
                    self.assertNotIn(
                        const.CONF_RECIPIENT_POSTAL_CODE, step["data"]
                    )
                    self.assertLessEqual(
                        len(step["data"][const.CONF_IMAP_MAILBOX]), 20
                    )


class OptionsFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = types.SimpleNamespace(
            entry_id="entry-id",
            unique_id="user@imap.example.org/INBOX",
            data={
                const.CONF_API_KEY: "old-api-key",
                const.CONF_TRACKING_FILE: "/config/tracking.json",
                const.CONF_TRACKING_NUMBERS: ["123"],
                const.CONF_ALLOWED_SENDERS: "@dhl.de",
                const.CONF_IMAP_HOST: "imap.example.org",
                const.CONF_IMAP_PORT: 993,
                const.CONF_IMAP_USER: "user",
                const.CONF_IMAP_PASS: "old-password",
                const.CONF_IMAP_MAILBOX: "INBOX",
            },
        )
        self.flow = config_flow.DHLTrackingOptionsFlow(self.entry)
        self.manager = types.SimpleNamespace(
            async_update_entry=Mock(),
            async_reload=AsyncMock(),
            async_entries=Mock(return_value=[self.entry]),
        )
        self.flow.hass = types.SimpleNamespace(config_entries=self.manager)

    async def test_form_does_not_expose_secrets(self):
        result = await self.flow.async_step_init()
        fields = {field.key: field for field in result["data_schema"].fields}
        self.assertIs(fields[const.CONF_API_KEY].default, UNDEFINED)
        self.assertIs(fields[const.CONF_IMAP_PASS].default, UNDEFINED)
        self.assertEqual(fields[const.CONF_TRACKING_NUMBERS].default, "123")
        self.assertEqual(fields[const.CONF_MAIL_SCAN_INTERVAL].default, "15")

    async def test_save_updates_entry_and_reloads(self):
        result = await self.flow.async_step_init({
            const.CONF_API_KEY: "",
            const.CONF_TRACKING_FILE: "/config/tracking.json",
            const.CONF_TRACKING_NUMBERS: "123, 456, 123",
            const.CONF_ALLOWED_SENDERS: "@dhl.de",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "user",
            const.CONF_IMAP_PASS: "",
            const.CONF_IMAP_MAILBOX: "INBOX",
        })
        data = self.manager.async_update_entry.call_args.kwargs["data"]
        self.assertEqual(data[const.CONF_API_KEY], "old-api-key")
        self.assertEqual(data[const.CONF_IMAP_PASS], "old-password")
        self.assertEqual(data[const.CONF_TRACKING_NUMBERS], ["123", "456"])
        self.assertEqual(
            self.manager.async_update_entry.call_args.kwargs["unique_id"],
            "user@imap.example.org/INBOX",
        )
        self.manager.async_reload.assert_awaited_once_with("entry-id")
        self.assertEqual(result["type"], "create_entry")

    async def test_duplicate_mailbox_shows_error(self):
        other = types.SimpleNamespace(
            entry_id="other-entry",
            unique_id="user@imap.example.org/INBOX",
        )
        self.manager.async_entries.return_value = [self.entry, other]
        self.entry.unique_id = "old@imap.example.org/INBOX"
        result = await self.flow.async_step_init({
            const.CONF_API_KEY: "",
            const.CONF_TRACKING_FILE: "/config/tracking.json",
            const.CONF_TRACKING_NUMBERS: "123",
            const.CONF_ALLOWED_SENDERS: "@dhl.de",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "user",
            const.CONF_IMAP_PASS: "",
            const.CONF_IMAP_MAILBOX: "INBOX",
        })
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["errors"], {"base": "already_configured"})
        self.manager.async_update_entry.assert_not_called()

    async def test_disabling_imap_clears_unique_id(self):
        result = await self.flow.async_step_init({
            const.CONF_API_KEY: "",
            const.CONF_TRACKING_FILE: "/config/tracking.json",
            const.CONF_TRACKING_NUMBERS: "123",
            const.CONF_ALLOWED_SENDERS: "@dhl.de",
            const.CONF_IMAP_HOST: "",
        })
        self.assertEqual(result["type"], "create_entry")
        self.assertIsNone(self.manager.async_update_entry.call_args.kwargs["unique_id"])


class CoordinatorTests(unittest.TestCase):
    def make_coordinator(self, numbers, tracking_file):
        instance = object.__new__(coordinator.DHLTrackingDataUpdateCoordinator)
        instance._tracking_numbers = numbers
        instance.tracking_file = str(tracking_file)
        return instance

    def test_merges_manual_and_file_numbers_without_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            tracking_file = Path(directory) / "tracking.json"
            tracking_file.write_text(json.dumps({
                "shipments": {"456": {}, "789": {}},
            }), encoding="utf-8")
            instance = self.make_coordinator(["123", "456"], tracking_file)
            self.assertEqual(
                instance._read_tracking_numbers(),
                ["123", "456", "789"],
            )

    def test_manual_numbers_work_without_tracking_file(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.make_coordinator(
                ["123"],
                Path(directory) / "missing.json",
            )
            self.assertEqual(instance._read_tracking_numbers(), ["123"])

    def test_missing_tracking_file_is_created_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            tracking_file = Path(directory) / "new.json"
            instance = self.make_coordinator([], tracking_file)
            self.assertEqual(instance._read_tracking_numbers(), [])
            self.assertTrue(tracking_file.exists())
            data = json.loads(tracking_file.read_text(encoding="utf-8"))
            self.assertEqual(data, {"updated": None, "shipments": {}})

    def test_unwritable_tracking_file_does_not_crash(self):
        with tempfile.TemporaryDirectory() as directory:
            blocker = Path(directory) / "blocker"
            blocker.write_text("x", encoding="utf-8")
            instance = self.make_coordinator([], blocker / "tracking.json")
            self.assertEqual(instance._read_tracking_numbers(), [])


class PollingIntervalTests(unittest.TestCase):
    def setUp(self):
        self.instance = object.__new__(coordinator.DHLTrackingDataUpdateCoordinator)
        self.now = datetime(2026, 12, 22, 13, 30, tzinfo=timezone.utc)

    def shipment(self, status="out-for-delivery", with_window=True):
        shipment = {"status": {"statusCode": status}}
        if with_window:
            shipment["estimatedDeliveryTimeFrame"] = {
                "estimatedFrom": "2026-12-22T13:00:00+00:00",
                "estimatedThrough": "2026-12-22T14:00:00+00:00",
            }
        return shipment

    def test_active_window_uses_ten_minutes_for_one_shipment(self):
        interval = self.instance._polling_interval(
            1, {"123": self.shipment()}, self.now
        )
        self.assertEqual(interval, timedelta(minutes=10))

    def test_window_interval_grows_with_shipment_count(self):
        interval = self.instance._polling_interval(
            2,
            {"123": self.shipment(), "456": self.shipment()},
            self.now,
        )
        self.assertEqual(interval, timedelta(minutes=15))

    def test_out_for_delivery_without_current_window_uses_30_minutes(self):
        interval = self.instance._polling_interval(
            1, {"123": self.shipment(with_window=False)}, self.now
        )
        self.assertEqual(interval, timedelta(minutes=30))

    def test_normal_polling_also_respects_daily_budget(self):
        shipments = {"123": self.shipment(status="transit", with_window=False)}
        self.assertEqual(
            self.instance._polling_interval(1, shipments, self.now),
            timedelta(minutes=60),
        )
        self.assertEqual(
            self.instance._polling_interval(10, shipments, self.now),
            timedelta(minutes=72),
        )

    def test_delivered_shipment_does_not_trigger_window_polling(self):
        interval = self.instance._polling_interval(
            1, {"123": self.shipment(status="delivered")}, self.now
        )
        self.assertEqual(interval, timedelta(minutes=60))


class MailPollingTests(unittest.IsolatedAsyncioTestCase):
    def make_coordinator(self, interval=15, enabled=True, entry=None):
        hass = types.SimpleNamespace()

        async def run_job(func):
            return func()

        hass.async_add_executor_job = run_job
        if entry is not None:
            hass.config_entries = types.SimpleNamespace(
                async_update_entry=Mock()
            )
        api = types.SimpleNamespace(async_track_all=AsyncMock(return_value={}))
        return coordinator.DHLTrackingDataUpdateCoordinator(
            hass,
            api,
            "/tmp/dhl-test-tracking.json",
            imap_cfg={"IMAP_HOST": "imap.example.org"},
            mail_scan_interval=interval,
            mail_scan_enabled=enabled,
            entry=entry,
        )

    async def test_force_scan_bypasses_interval(self):
        instance = self.make_coordinator(interval=60)
        instance._last_mail_scan = datetime.now(timezone.utc)
        with patch.object(coordinator, "fetch_new_shipments", return_value=[{"number": "123"}]) as fetch, patch.object(
            coordinator, "merge_into_json", return_value=1
        ) as merge:
            added = await instance.async_scan_mailbox(force=True)
        self.assertEqual(added, 1)
        fetch.assert_called_once()
        merge.assert_called_once()

    async def test_regular_scan_respects_interval(self):
        instance = self.make_coordinator(interval=60)
        instance._last_mail_scan = datetime.now(timezone.utc)
        with patch.object(coordinator, "fetch_new_shipments") as fetch:
            added = await instance.async_scan_mailbox()
        self.assertEqual(added, 0)
        fetch.assert_not_called()

    async def test_manual_poll_refreshes_once(self):
        instance = self.make_coordinator()
        instance.async_refresh = AsyncMock()
        with patch.object(coordinator, "fetch_new_shipments", return_value=[]) as fetch:
            await instance.async_manual_poll()
        fetch.assert_called_once()
        instance.async_refresh.assert_awaited_once_with()

    async def test_scheduled_poll_refreshes_only_for_new_numbers(self):
        instance = self.make_coordinator()
        instance._last_mail_scan = datetime.now(timezone.utc)
        instance.async_request_refresh = AsyncMock()
        with patch.object(coordinator, "fetch_new_shipments", return_value=[{"number": "123"}]), patch.object(
            coordinator, "merge_into_json", return_value=1
        ):
            await instance.async_scheduled_mail_poll()
        instance.async_request_refresh.assert_awaited_once_with()

    async def test_scheduled_poll_without_new_numbers_does_not_refresh(self):
        instance = self.make_coordinator()
        instance.async_request_refresh = AsyncMock()
        with patch.object(coordinator, "fetch_new_shipments", return_value=[]):
            await instance.async_scheduled_mail_poll()
        instance.async_request_refresh.assert_not_awaited()

    async def test_scheduled_poll_skips_when_automatic_scan_is_disabled(self):
        instance = self.make_coordinator(enabled=False)
        instance.async_request_refresh = AsyncMock()

        with patch.object(coordinator, "fetch_new_shipments") as fetch:
            await instance.async_scheduled_mail_poll()

        fetch.assert_not_called()
        instance.async_request_refresh.assert_not_awaited()

    async def test_regular_scan_skips_when_automatic_scan_is_disabled(self):
        instance = self.make_coordinator(enabled=False)

        with patch.object(coordinator, "fetch_new_shipments") as fetch:
            added = await instance.async_scan_mailbox()

        self.assertEqual(added, 0)
        fetch.assert_not_called()

    async def test_manual_poll_still_works_when_automatic_scan_is_disabled(self):
        instance = self.make_coordinator(enabled=False)
        instance.async_refresh = AsyncMock()

        with patch.object(coordinator, "fetch_new_shipments", return_value=[]) as fetch:
            await instance.async_manual_poll()

        fetch.assert_called_once()
        instance.async_refresh.assert_awaited_once_with()

    async def test_mail_scan_switch_state_is_persisted(self):
        entry = types.SimpleNamespace(
            entry_id="entry-id",
            data={const.CONF_MAIL_SCAN_ENABLED: True},
        )
        instance = self.make_coordinator(entry=entry)

        await instance.async_set_mail_scan_enabled(False)

        self.assertFalse(instance.mail_scan_enabled)
        update = instance.hass.config_entries.async_update_entry
        self.assertEqual(update.call_args.args[0], entry)
        self.assertFalse(
            update.call_args.kwargs["data"][const.CONF_MAIL_SCAN_ENABLED]
        )

    async def test_manual_scan_error_is_visible(self):
        instance = self.make_coordinator()
        with patch.object(coordinator, "fetch_new_shipments", side_effect=OSError("offline")):
            with self.assertRaises(exceptions.HomeAssistantError):
                await instance.async_scan_mailbox(force=True)


class MailButtonTests(unittest.IsolatedAsyncioTestCase):
    async def test_button_press_calls_manual_poll(self):
        instance = types.SimpleNamespace(async_manual_poll=AsyncMock())
        entry = types.SimpleNamespace(entry_id="entry-id", title="DHL Tracking (user@host)")
        entity = button.DHLMailPollButton(instance, entry)
        await entity.async_press()
        instance.async_manual_poll.assert_awaited_once_with()
        self.assertEqual(entity.unique_id, "entry-id_mail_poll")
        self.assertEqual(
            entity.device_info["name"], "DHL Tracking (user@host)"
        )

    async def test_button_setup_works_with_empty_shipments(self):
        listeners = []

        def add_listener(listener):
            listeners.append(listener)
            return lambda: None

        instance = types.SimpleNamespace(
            imap_configured=True,
            data={},
            async_add_listener=add_listener,
        )
        entry = types.SimpleNamespace(
            entry_id="entry-id", title="DHL Tracking", async_on_unload=Mock()
        )
        hass = types.SimpleNamespace(data={const.DOMAIN: {"entry-id": instance}})
        add_entities = Mock()
        await button.async_setup_entry(hass, entry, add_entities)
        entities = add_entities.call_args.args[0]
        self.assertEqual(len(entities), 1)
        self.assertIsInstance(entities[0], button.DHLMailPollButton)
        entry.async_on_unload.assert_called_once()


class SwitchTests(unittest.IsolatedAsyncioTestCase):
    async def test_switch_toggles_automatic_mail_scan(self):
        instance = types.SimpleNamespace(
            mail_scan_enabled=True,
            async_set_mail_scan_enabled=AsyncMock(),
        )
        entry = types.SimpleNamespace(
            entry_id="entry-id", title="DHL Tracking"
        )
        entity = switch_platform.DHLMailScanSwitch(instance, entry)

        self.assertEqual(entity.unique_id, "entry-id_mail_scan_enabled")
        self.assertEqual(entity.name, "DHL Automatischer Mailabruf")
        self.assertTrue(entity.is_on)
        self.assertEqual(entity.icon, "mdi:email-sync")
        self.assertEqual(
            entity.device_info["identifiers"], {(const.DOMAIN, "entry-id")}
        )

        await entity.async_turn_off()
        instance.async_set_mail_scan_enabled.assert_awaited_with(False)
        instance.mail_scan_enabled = False
        self.assertEqual(entity.icon, "mdi:email-off")

        await entity.async_turn_on()
        instance.async_set_mail_scan_enabled.assert_awaited_with(True)

    async def test_switch_is_only_created_with_imap(self):
        for imap_configured, expected in ((False, 0), (True, 1)):
            instance = types.SimpleNamespace(imap_configured=imap_configured)
            entry = types.SimpleNamespace(
                entry_id="entry-id", title="DHL Tracking"
            )
            hass = types.SimpleNamespace(
                data={const.DOMAIN: {"entry-id": instance}}
            )
            added = []

            await switch_platform.async_setup_entry(hass, entry, added.extend)

            self.assertEqual(len(added), expected)
            if expected:
                self.assertIsInstance(added[0], switch_platform.DHLMailScanSwitch)


class EntityUniqueIdTests(unittest.TestCase):
    def make_coordinator(self):
        return types.SimpleNamespace(data={
            "123": {"status": {"description": "Ok"}, "events": []},
        })

    def test_unique_ids_are_scoped_per_entry(self):
        instance = self.make_coordinator()
        entities = [
            sensor.DHLStatusSensor(instance, "123", "entry-1"),
            sensor.DHLLastEventSensor(instance, "123", "entry-1"),
            sensor.DHLDeliveryWindowSensor(instance, "123", "entry-1"),
            binary_sensor.DHLLiveTrackingSensor(instance, "123", "entry-1"),
            button.DHLDeleteButton(instance, "123", "entry-1"),
        ]
        self.assertEqual(
            [entity.unique_id for entity in entities],
            [
                "entry-1_123_status",
                "entry-1_123_last_event",
                "entry-1_123_delivery_window",
                "entry-1_123_live",
                "entry-1_123_delete",
            ],
        )

    def test_same_number_in_other_entry_does_not_collide(self):
        instance = self.make_coordinator()
        first = sensor.DHLStatusSensor(instance, "123", "entry-1")
        second = sensor.DHLStatusSensor(instance, "123", "entry-2")
        self.assertNotEqual(first.unique_id, second.unique_id)
        self.assertNotEqual(
            first.device_info["identifiers"], second.device_info["identifiers"]
        )


class SensorSetupTests(unittest.IsolatedAsyncioTestCase):
    def test_party_sensor_strips_asterisks_from_existing_metadata(self):
        instance = types.SimpleNamespace(data={
            "123": {
                "details": {
                    "sender": {
                        "name": "**Beispiel Shop GmbH**",
                        "source": "imap mailwatch",
                    },
                },
            },
        })

        entity = sensor.DHLSenderSensor(instance, "123", "entry-1")

        self.assertEqual(entity.native_value, "Beispiel Shop GmbH")

    async def test_shipment_setup_without_metadata_excludes_party_sensors(self):
        instance = types.SimpleNamespace(
            data={"123": {}},
            imap_configured=False,
            async_add_listener=lambda listener: lambda: None,
        )
        entry = types.SimpleNamespace(
            entry_id="entry-1",
            title="DHL Tracking",
            async_on_unload=Mock(),
        )
        hass = types.SimpleNamespace(data={const.DOMAIN: {"entry-1": instance}})
        added = []

        await sensor.async_setup_entry(hass, entry, added.extend)

        self.assertEqual(
            {entity.unique_id for entity in added},
            {
                "entry-1_last_api_poll",
                "entry-1_123_status",
                "entry-1_123_last_event",
                "entry-1_123_delivery_window",
            },
        )

    async def test_shipment_setup_adds_party_sensors_with_mail_metadata(self):
        instance = types.SimpleNamespace(
            data={
                "123": {
                    "details": {
                        "sender": {
                            "name": "Beispiel Shop GmbH",
                            "source": "imap mailwatch",
                        },
                        "receiver": {
                            "name": "Max Mustermann",
                            "source": "imap mailwatch",
                        },
                    },
                },
            },
            imap_configured=False,
            async_add_listener=lambda listener: lambda: None,
        )
        entry = types.SimpleNamespace(
            entry_id="entry-1",
            title="DHL Tracking",
            async_on_unload=Mock(),
        )
        hass = types.SimpleNamespace(data={const.DOMAIN: {"entry-1": instance}})
        added = []

        await sensor.async_setup_entry(hass, entry, added.extend)

        entities = {entity.unique_id: entity for entity in added}
        self.assertEqual(
            set(entities),
            {
                "entry-1_last_api_poll",
                "entry-1_123_status",
                "entry-1_123_last_event",
                "entry-1_123_delivery_window",
                "entry-1_123_sender",
                "entry-1_123_receiver",
            },
        )
        sender = entities["entry-1_123_sender"]
        receiver = entities["entry-1_123_receiver"]
        self.assertEqual(sender.native_value, "Beispiel Shop GmbH")
        self.assertEqual(sender.extra_state_attributes, {"source": "imap mailwatch"})
        self.assertEqual(receiver.native_value, "Max Mustermann")
        self.assertEqual(receiver.extra_state_attributes, {"source": "imap mailwatch"})

    async def test_party_sensor_appears_when_metadata_arrives_later(self):
        listeners = []

        def add_listener(listener):
            listeners.append(listener)
            return lambda: None

        instance = types.SimpleNamespace(
            data={"123": {"details": {}}},
            imap_configured=False,
            async_add_listener=add_listener,
        )
        entry = types.SimpleNamespace(
            entry_id="entry-1",
            title="DHL Tracking",
            async_on_unload=Mock(),
        )
        hass = types.SimpleNamespace(data={const.DOMAIN: {"entry-1": instance}})
        added = []
        await sensor.async_setup_entry(hass, entry, added.extend)
        initial_count = len(added)

        instance.data = {
            "123": {
                "details": {
                    "sender": {
                        "name": "Beispiel Shop GmbH",
                        "source": "imap mailwatch",
                    },
                },
            },
        }
        listeners[0]()
        listeners[0]()

        self.assertEqual(len(added), initial_count + 1)
        self.assertEqual(added[-1].unique_id, "entry-1_123_sender")
        self.assertEqual(added[-1].native_value, "Beispiel Shop GmbH")


class DeliveryWindowTests(unittest.TestCase):
    def make_sensor(self, shipment):
        instance = types.SimpleNamespace(data={"123": shipment})
        return sensor.DHLDeliveryWindowSensor(instance, "123", "entry-1")

    def test_formats_window_and_exposes_raw_values(self):
        entity = self.make_sensor({
            "estimatedDeliveryTimeFrame": {
                "estimatedFrom": "2026-12-22T13:25:00+00:00",
                "estimatedThrough": "2026-12-22T14:55:00+00:00",
            },
            "estimatedTimeOfDeliveryRemark": "Heute zwischen 13:25 und 14:55 Uhr",
        })

        self.assertEqual(entity.native_value, "22.12.2026, 13:25 - 14:55")
        self.assertEqual(
            entity.extra_state_attributes["estimated_from"],
            "2026-12-22T13:25:00+00:00",
        )
        self.assertEqual(
            entity.extra_state_attributes["estimated_through"],
            "2026-12-22T14:55:00+00:00",
        )

    def test_single_estimated_delivery_time_is_supported(self):
        entity = self.make_sensor({
            "estimatedTimeOfDelivery": "2026-12-22T16:30:00+00:00",
        })

        self.assertEqual(entity.native_value, "22.12.2026, 16:30")
        self.assertIsNone(entity.extra_state_attributes["estimated_through"])

    def test_remark_is_fallback_and_missing_window_is_unknown(self):
        remark = self.make_sensor({
            "estimatedTimeOfDeliveryRemark": "Zustellung voraussichtlich heute",
        })
        missing = self.make_sensor({})

        self.assertEqual(remark.native_value, "Zustellung voraussichtlich heute")
        self.assertIsNone(missing.native_value)
        self.assertEqual(missing.extra_state_attributes, {})

    def test_delivered_window_shows_delivered_instead_of_unknown(self):
        entity = self.make_sensor({"status": {"statusCode": "delivered"}})

        self.assertEqual(entity.native_value, "Zugestellt")
        self.assertEqual(entity.extra_state_attributes, {})


class EntityHelperTests(unittest.TestCase):
    def test_new_shipments_add_entities_only_once(self):
        listeners = []

        def add_listener(listener):
            listeners.append(listener)
            return lambda: None

        instance = types.SimpleNamespace(data={"123": {}}, async_add_listener=add_listener)
        entry = types.SimpleNamespace(async_on_unload=Mock())
        added = []
        entity_helpers.track_shipment_entities(
            instance,
            entry,
            added.extend,
            lambda coordinator, number: [f"{number}-status", f"{number}-event"],
        )
        self.assertEqual(added, ["123-status", "123-event"])
        instance.data = {"123": {}, "456": {}}
        listeners[0]()
        self.assertEqual(added, ["123-status", "123-event", "456-status", "456-event"])
        listeners[0]()
        self.assertEqual(len(added), 4)

    def test_late_entity_is_added_to_existing_shipment_only_once(self):
        listeners = []

        def add_listener(listener):
            listeners.append(listener)
            return lambda: None

        instance = types.SimpleNamespace(
            data={"123": {"details": {}}},
            async_add_listener=add_listener,
        )
        entry = types.SimpleNamespace(async_on_unload=Mock())
        added = []

        def factory(coordinator, number):
            entities = [types.SimpleNamespace(unique_id=f"{number}-status")]
            details = coordinator.data[number].get("details", {})
            if details.get("sender", {}).get("name"):
                entities.append(types.SimpleNamespace(unique_id=f"{number}-sender"))
            return entities

        entity_helpers.track_shipment_entities(
            instance, entry, added.extend, factory
        )
        instance.data = {
            "123": {
                "details": {
                    "sender": {"name": "Beispiel Shop GmbH"},
                },
            },
        }
        listeners[0]()
        listeners[0]()

        self.assertEqual(
            [entity.unique_id for entity in added],
            ["123-status", "123-sender"],
        )

    def test_explicitly_deleted_shipment_can_be_added_again(self):
        listeners = []

        def add_listener(listener):
            listeners.append(listener)
            return lambda: None

        instance = types.SimpleNamespace(
            data={"123": {}},
            deleted_numbers=set(),
            async_add_listener=add_listener,
        )
        entry = types.SimpleNamespace(async_on_unload=Mock())
        added = []
        entity_helpers.track_shipment_entities(
            instance,
            entry,
            added.extend,
            lambda coordinator, number: [f"{number}-status"],
        )
        instance.data = {}
        instance.deleted_numbers.add("123")
        listeners[0]()
        instance.data = {"123": {}}
        instance.deleted_numbers.clear()
        listeners[0]()

        self.assertEqual(added, ["123-status", "123-status"])


class SetupTests(unittest.IsolatedAsyncioTestCase):
    def test_rate_limiter_is_shared_per_api_key(self):
        hass = types.SimpleNamespace(data={})
        with patch.object(
            setup,
            "DHLTrackingApiRateLimiter",
            side_effect=lambda hass, key: object(),
        ) as constructor:
            first = setup._get_rate_limiter(hass, "secret-key")
            second = setup._get_rate_limiter(hass, "secret-key")
            other = setup._get_rate_limiter(hass, "other-key")

        self.assertIs(first, second)
        self.assertIsNot(first, other)
        self.assertEqual(constructor.call_count, 2)
        keys = hass.data[const.API_RATE_LIMITERS_KEY]
        self.assertEqual(len(keys), 2)
        self.assertTrue(all(len(key) == 64 for key in keys))
        self.assertNotIn("secret-key", keys)

    async def test_setup_maps_imap_config_and_registers_timer(self):
        created = []

        class FakeCoordinator:
            def __init__(self, hass, api, tracking_file, **kwargs):
                self.kwargs = kwargs
                self.data = {}
                self.scan_calls = 0
                self.imap_configured = kwargs["imap_cfg"] is not None
                self.mail_scan_interval = timedelta(minutes=kwargs["mail_scan_interval"])
                created.append(self)

            async def async_scan_mailbox(self):
                self.scan_calls += 1
                return 0

            async def async_config_entry_first_refresh(self):
                self.data = {}

            async def async_scheduled_mail_poll(self):
                pass

        entry = types.SimpleNamespace(
            entry_id="entry-id",
            async_on_unload=Mock(),
            data={
                const.CONF_API_KEY: "api-key",
                const.CONF_TRACKING_FILE: "/config/tracking.json",
                const.CONF_TRACKING_NUMBERS: ["123"],
                const.CONF_ALLOWED_SENDERS: "@dhl.de",
                const.CONF_IMAP_HOST: "imap.example.org",
                const.CONF_IMAP_PORT: 993,
                const.CONF_IMAP_USER: "user",
                const.CONF_IMAP_PASS: "password",
                const.CONF_IMAP_MAILBOX: "INBOX",
                const.CONF_MAIL_SCAN_INTERVAL: 5,
            },
        )
        hass = types.SimpleNamespace(
            data={},
            config_entries=types.SimpleNamespace(async_forward_entry_setups=AsyncMock()),
        )
        unsubscribe = Mock()
        with patch.object(setup, "DHLTrackingDataUpdateCoordinator", FakeCoordinator), patch.object(
            setup, "DHLTrackingApi", return_value=object()
        ), patch.object(setup, "async_get_clientsession", return_value=object()), patch.object(
            setup, "async_track_time_interval", return_value=unsubscribe
        ) as track:
            result = await setup.async_setup_entry(hass, entry)

        self.assertTrue(result)
        instance = created[0]
        self.assertEqual(instance.scan_calls, 1)
        self.assertIs(instance.kwargs["entry"], entry)
        self.assertTrue(instance.kwargs["mail_scan_enabled"])
        self.assertEqual(instance.kwargs["mail_scan_interval"], 5)
        self.assertEqual(instance.kwargs["imap_cfg"], {
            "IMAP_HOST": "imap.example.org",
            "IMAP_PORT": 993,
            "MAIL_USER": "user",
            "MAIL_PASS": "password",
            "MAILBOX": "INBOX",
        })
        self.assertEqual(track.call_args.args[0], hass)
        self.assertEqual(track.call_args.args[2], timedelta(minutes=5))
        entry.async_on_unload.assert_called_once_with(unsubscribe)


class MigrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_v4_migration_removes_legacy_postal_code_and_party_entities(self):
        entry = types.SimpleNamespace(
            entry_id="entry-id",
            version=4,
            data={
                const.CONF_API_KEY: "api-key",
                const.CONF_RECIPIENT_POSTAL_CODE: "12345",
            },
        )
        manager = types.SimpleNamespace(async_update_entry=Mock())
        hass = types.SimpleNamespace(config_entries=manager)
        registry = Mock()
        entities = [
            types.SimpleNamespace(
                unique_id="entry-id_123_sender",
                entity_id="sensor.old_sender",
            ),
            types.SimpleNamespace(
                unique_id="entry-id_123_receiver",
                entity_id="sensor.old_receiver",
            ),
            types.SimpleNamespace(
                unique_id="entry-id_123_status",
                entity_id="sensor.status",
            ),
            types.SimpleNamespace(
                unique_id="entry-id_123_sender_extra",
                entity_id="sensor.other",
            ),
        ]

        with patch.object(setup.er, "async_get", return_value=registry), patch.object(
            setup.er,
            "async_entries_for_config_entry",
            return_value=entities,
        ):
            result = await setup.async_migrate_entry(hass, entry)

        self.assertTrue(result)
        update = manager.async_update_entry.call_args.kwargs
        self.assertEqual(update["version"], 5)
        self.assertNotIn(const.CONF_RECIPIENT_POSTAL_CODE, update["data"])
        self.assertEqual(
            [call.args[0] for call in registry.async_remove.call_args_list],
            ["sensor.old_sender", "sensor.old_receiver"],
        )

    def test_config_flow_version_matches_migration(self):
        self.assertEqual(config_flow.DHLTrackingConfigFlow.VERSION, 5)


class FakeResponse:
    def __init__(self, status, headers=None, payload=None):
        self.status = status
        self.headers = headers or {}
        self.payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def text(self):
        return ""

    async def json(self):
        return self.payload


class ApiRateLimiterTests(unittest.IsolatedAsyncioTestCase):
    def make_limiter(self, now):
        limiter = real_api.DHLTrackingApiRateLimiter()
        limiter._loaded = True
        limiter._day = now.date().isoformat()
        return limiter

    async def test_requests_are_spaced_by_five_seconds(self):
        now = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)
        limiter = self.make_limiter(now)
        limiter._last_request = now - timedelta(seconds=2)

        with patch.object(real_api, "_utcnow", return_value=now), patch.object(
            real_api.asyncio, "sleep", new=AsyncMock()
        ) as sleep:
            await limiter.async_acquire()

        sleep.assert_awaited_once()
        self.assertAlmostEqual(sleep.await_args.args[0], 3)

    async def test_daily_limit_blocks_request_until_utc_reset(self):
        now = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)
        limiter = self.make_limiter(now)
        limiter._count = const.API_DAILY_CALL_LIMIT

        with patch.object(real_api, "_utcnow", return_value=now):
            with self.assertRaises(real_api.DHLTrackingRateLimitError) as ctx:
                await limiter.async_acquire()

        self.assertEqual(ctx.exception.retry_after, timedelta(hours=10))

    async def test_persisted_state_is_loaded_and_updated(self):
        now = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)
        limiter = real_api.DHLTrackingApiRateLimiter()
        limiter._store = types.SimpleNamespace(
            async_load=AsyncMock(return_value={
                "day": now.date().isoformat(),
                "count": 7,
                "last_request": (now - timedelta(seconds=10)).isoformat(),
            }),
            async_save=AsyncMock(),
        )

        with patch.object(real_api, "_utcnow", return_value=now):
            await limiter.async_acquire()

        self.assertEqual(limiter._count, 8)
        saved = limiter._store.async_save.await_args.args[0]
        self.assertEqual(saved["day"], now.date().isoformat())
        self.assertEqual(saved["count"], 8)
        self.assertEqual(saved["last_request"], now.isoformat())


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_omits_legacy_postal_code(self):
        limiter = types.SimpleNamespace(async_acquire=AsyncMock())
        session = types.SimpleNamespace(
            get=Mock(return_value=FakeResponse(200, payload={
                "shipments": [{"id": "123", "details": {}}],
            }))
        )
        client = real_api.DHLTrackingApi(
            "key", session, rate_limiter=limiter
        )

        await client.async_track("123")

        self.assertEqual(session.get.call_args.kwargs["params"], {
            "trackingNumber": "123",
            "language": "de",
        })

    async def test_http_429_preserves_retry_after(self):
        limiter = types.SimpleNamespace(async_acquire=AsyncMock())
        session = types.SimpleNamespace(
            get=Mock(return_value=FakeResponse(429, {"Retry-After": "120"}))
        )
        client = real_api.DHLTrackingApi(
            "key", session, rate_limiter=limiter
        )

        with self.assertRaises(real_api.DHLTrackingRateLimitError) as ctx:
            await client.async_track("123")

        self.assertEqual(ctx.exception.retry_after, timedelta(seconds=120))
        limiter.async_acquire.assert_awaited_once()

    async def test_rate_limit_stops_remaining_batch(self):
        client = real_api.DHLTrackingApi(
            "key",
            types.SimpleNamespace(),
            rate_limiter=types.SimpleNamespace(async_acquire=AsyncMock()),
        )
        client.async_track = AsyncMock(
            side_effect=real_api.DHLTrackingRateLimitError("limit")
        )

        with self.assertRaises(real_api.DHLTrackingRateLimitError):
            await client.async_track_all(["123", "456"])

        self.assertEqual(client.async_track.await_count, 1)


class FakeHass:
    async def async_add_executor_job(self, func, *args):
        return func(*args)


class StatusEntityTests(unittest.IsolatedAsyncioTestCase):
    def make_coordinator(
        self, tmpdir, imap_cfg=None, fake_api=None, numbers=None, entry=None, hass=None
    ):
        return coordinator.DHLTrackingDataUpdateCoordinator(
            hass or FakeHass(),
            fake_api or types.SimpleNamespace(async_track_all=AsyncMock(return_value={})),
            str(Path(tmpdir) / "tracking.json"),
            tracking_numbers=numbers or [],
            imap_cfg=imap_cfg,
            allowed_senders=["@dhl.de"],
            entry=entry,
        )

    async def test_api_poll_success_is_tracked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = self.make_coordinator(tmpdir, numbers=["123"])
            self.assertIsNone(coord.last_api_poll)
            self.assertIsNone(coord.last_api_poll_success)
            await coord._async_update_data()
            self.assertIsNotNone(coord.last_api_poll)
            self.assertIsNotNone(coord.last_api_poll.tzinfo)
            self.assertTrue(coord.last_api_poll_success)
            self.assertFalse(coord.api_poll_idle)

    async def test_mail_party_metadata_preserves_api_details(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            number = "000000000001"
            sender = {"name": "Beispiel Shop GmbH", "source": "imap mailwatch"}
            receiver = {"name": "Max Mustermann", "source": "imap mailwatch"}
            tracking_file = Path(tmpdir) / "tracking.json"
            tracking_file.write_text(json.dumps({
                "shipments": {number: {"sender": sender, "receiver": receiver}},
            }), encoding="utf-8")
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(return_value={
                    number: {
                        "status": {"statusCode": "transit"},
                        "details": {"product": {"productName": "DHL Paket"}},
                    },
                }),
            )
            coord = self.make_coordinator(tmpdir, fake_api=fake_api)

            result = await coord._async_update_data()

            details = result[number]["details"]
            self.assertEqual(details["product"], {"productName": "DHL Paket"})
            self.assertEqual(details["sender"], sender)
            self.assertEqual(details["receiver"], receiver)

    async def test_empty_queue_skips_api_and_reports_idle(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(return_value={})
            )
            coord = self.make_coordinator(tmpdir, fake_api=fake_api)
            previous_poll = datetime.now(timezone.utc) - timedelta(minutes=17)
            coord._last_api_poll = previous_poll
            coord._last_api_poll_success = False

            result = await coord._async_update_data()

            self.assertEqual(result, {})
            fake_api.async_track_all.assert_not_awaited()
            self.assertEqual(coord.last_api_poll, previous_poll)
            self.assertFalse(coord.last_api_poll_success)
            self.assertTrue(coord.api_poll_idle)
            entry = types.SimpleNamespace(
                entry_id="entry-id", title="DHL Tracking"
            )
            status = binary_sensor.DHLApiPollStatusSensor(coord, entry)
            self.assertIsNone(status.is_on)
            self.assertEqual(status.icon, "mdi:sleep")
            self.assertEqual(status.extra_state_attributes, {"status": "idle"})

    async def test_api_poll_failure_is_tracked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(side_effect=Exception("boom"))
            )
            coord = self.make_coordinator(
                tmpdir, fake_api=fake_api, numbers=["123"]
            )
            with self.assertRaises(update_coordinator.UpdateFailed):
                await coord._async_update_data()
            self.assertIsNotNone(coord.last_api_poll)
            self.assertFalse(coord.last_api_poll_success)

    async def test_api_auth_failure_is_tracked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(side_effect=api.DHLTrackingAuthError("401"))
            )
            coord = self.make_coordinator(
                tmpdir, fake_api=fake_api, numbers=["123"]
            )
            with self.assertRaises(update_coordinator.UpdateFailed):
                await coord._async_update_data()
            self.assertFalse(coord.last_api_poll_success)

    async def test_rate_limit_failure_backs_off(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(
                    side_effect=api.DHLTrackingRateLimitError(
                        "limit", timedelta(hours=2)
                    )
                )
            )
            coord = self.make_coordinator(
                tmpdir, fake_api=fake_api, numbers=["123"]
            )

            with self.assertRaises(update_coordinator.UpdateFailed):
                await coord._async_update_data()

            self.assertFalse(coord.last_api_poll_success)
            self.assertEqual(coord.update_interval, timedelta(hours=2))

    async def test_delete_removes_sources_data_and_registry_entries(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tracking_file = Path(tmpdir) / "tracking.json"
            tracking_file.write_text(json.dumps({
                "shipments": {"123": {}, "456": {}},
            }), encoding="utf-8")
            entry = types.SimpleNamespace(
                entry_id="entry-id",
                data={const.CONF_TRACKING_NUMBERS: ["123", "789"]},
            )
            hass = FakeHass()
            hass.config_entries = types.SimpleNamespace(
                async_update_entry=Mock()
            )
            coord = self.make_coordinator(
                tmpdir,
                numbers=["123", "789"],
                entry=entry,
                hass=hass,
            )
            coord.data = {"123": {"status": {}}, "456": {"status": {}}}
            coord._delivered_cleanup = {"123": datetime.now(timezone.utc)}
            entity_registry = Mock()
            device_registry = Mock()
            device_registry.async_get_device.return_value = types.SimpleNamespace(
                id="device-123"
            )
            entities = [
                types.SimpleNamespace(
                    unique_id="entry-id_123_status",
                    entity_id="sensor.dhl_123",
                ),
                types.SimpleNamespace(
                    unique_id="entry-id_last_api_poll",
                    entity_id="sensor.last_poll",
                ),
                types.SimpleNamespace(
                    unique_id="entry-id_1234_status",
                    entity_id="sensor.dhl_1234",
                ),
            ]

            with patch.object(
                coordinator.er, "async_get", return_value=entity_registry
            ), patch.object(
                coordinator.er,
                "async_entries_for_config_entry",
                return_value=entities,
            ), patch.object(
                coordinator.dr, "async_get", return_value=device_registry
            ):
                await coord.async_delete_parcel("123")

            stored = json.loads(tracking_file.read_text(encoding="utf-8"))
            self.assertEqual(stored["shipments"], {"456": {}})
            entry_data = hass.config_entries.async_update_entry.call_args.kwargs[
                "data"
            ]
            self.assertEqual(entry_data[const.CONF_TRACKING_NUMBERS], ["789"])
            self.assertEqual(coord._tracking_numbers, ["789"])
            self.assertEqual(coord.data, {"456": {"status": {}}})
            entity_registry.async_remove.assert_called_once_with("sensor.dhl_123")
            device_registry.async_get_device.assert_called_once_with(
                identifiers={(const.DOMAIN, "entry-id_123")}
            )
            device_registry.async_remove_device.assert_called_once_with("device-123")
            self.assertEqual(coord.deleted_numbers, {"123"})
            self.assertNotIn("123", coord._delivered_cleanup)
            self.assertEqual(coord._read_tracking_numbers(), ["789", "456"])

    async def test_delivered_shipment_is_not_fetched_again(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            shipment = {"status": {"statusCode": "delivered"}}
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(side_effect=[{"123": shipment}, {}])
            )
            coord = self.make_coordinator(
                tmpdir, fake_api=fake_api, numbers=["123"]
            )

            first = await coord._async_update_data()
            coord.data = first
            second = await coord._async_update_data()

            self.assertEqual(second, first)
            fake_api.async_track_all.assert_awaited_once_with(["123"])
            self.assertTrue(coord.api_poll_idle)

    async def test_delivered_shipment_expires_without_new_fetch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            shipment = {"status": {"statusCode": "delivered"}}
            fake_api = types.SimpleNamespace(
                async_track_all=AsyncMock(return_value={})
            )
            coord = self.make_coordinator(
                tmpdir, fake_api=fake_api, numbers=["123"]
            )
            coord.data = {"123": shipment}
            coord._delivered_cleanup = {
                "123": datetime.now(timezone.utc)
                - const.DELIVERED_RETENTION
                - timedelta(seconds=1)
            }

            result = await coord._async_update_data()

            self.assertEqual(result, {})
            fake_api.async_track_all.assert_not_awaited()
            self.assertTrue(coord.api_poll_idle)

    async def test_mail_scan_success_is_tracked_and_notifies_listeners(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = self.make_coordinator(tmpdir, imap_cfg={"IMAP_HOST": "x"})
            notified = []
            coord.async_add_listener(lambda: notified.append(True))
            with patch.object(coordinator, "fetch_new_shipments", return_value=[{"number": "123"}]), patch.object(
                coordinator, "merge_into_json", return_value=1
            ):
                added = await coord.async_scan_mailbox(force=True)
            self.assertEqual(added, 1)
            self.assertTrue(coord.last_mail_scan_success)
            self.assertIsNotNone(coord.last_mail_scan)
            self.assertIsNotNone(coord.last_mail_scan.tzinfo)
            self.assertEqual(len(notified), 1)

    async def test_mail_scan_failure_is_tracked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = self.make_coordinator(tmpdir, imap_cfg={"IMAP_HOST": "x"})
            with patch.object(
                coordinator, "fetch_new_shipments", side_effect=Exception("imap down")
            ):
                with self.assertRaises(exceptions.HomeAssistantError):
                    await coord.async_scan_mailbox(force=True)
            self.assertFalse(coord.last_mail_scan_success)
            self.assertIsNotNone(coord.last_mail_scan)

    async def test_mail_scan_failure_without_force_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = self.make_coordinator(tmpdir, imap_cfg={"IMAP_HOST": "x"})
            with patch.object(
                coordinator, "fetch_new_shipments", side_effect=Exception("imap down")
            ):
                self.assertEqual(await coord.async_scan_mailbox(), 0)
            self.assertFalse(coord.last_mail_scan_success)

    def test_disabled_mail_scan_has_neutral_status(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = self.make_coordinator(
                tmpdir, imap_cfg={"IMAP_HOST": "imap.example.org"}
            )
            coord._mail_scan_enabled = False
            coord._last_mail_scan_success = True
            entry = types.SimpleNamespace(
                entry_id="entry-id", title="DHL Tracking"
            )
            status = binary_sensor.DHLMailScanStatusSensor(coord, entry)

            self.assertIsNone(status.is_on)
            self.assertEqual(status.icon, "mdi:email-off")
            self.assertEqual(status.extra_state_attributes, {
                "automatic_enabled": False,
                "status": "disabled",
                "last_success": True,
            })

    def test_delivered_status_uses_final_text(self):
        instance = types.SimpleNamespace(data={
            "123": {
                "status": {
                    "statusCode": "delivered",
                    "description": "Die Sendung wurde zugestellt.",
                }
            }
        })
        entity = sensor.DHLStatusSensor(instance, "123", "entry-id")

        self.assertEqual(entity.native_value, "Zugestellt")

    def test_status_entities_reflect_coordinator_state(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = self.make_coordinator(tmpdir, imap_cfg={"IMAP_HOST": "x"})
            entry = types.SimpleNamespace(entry_id="entry-id", title="DHL Tracking")
            last_poll = sensor.DHLLastApiPollSensor(coord, entry)
            last_mail = sensor.DHLLastMailScanSensor(coord, entry)
            poll_ok = binary_sensor.DHLApiPollStatusSensor(coord, entry)
            mail_ok = binary_sensor.DHLMailScanStatusSensor(coord, entry)

            self.assertEqual(last_poll.unique_id, "entry-id_last_api_poll")
            self.assertEqual(last_mail.unique_id, "entry-id_last_mail_scan")
            self.assertEqual(poll_ok.unique_id, "entry-id_api_poll_success")
            self.assertEqual(mail_ok.unique_id, "entry-id_mail_scan_success")
            self.assertEqual(
                last_poll.device_info["identifiers"], {(const.DOMAIN, "entry-id")}
            )
            self.assertTrue(last_poll.available)
            self.assertTrue(poll_ok.available)

            self.assertIsNone(last_poll.native_value)
            self.assertIsNone(last_mail.native_value)
            self.assertIsNone(poll_ok.is_on)
            self.assertIsNone(mail_ok.is_on)

            coord._last_api_poll = datetime.now(timezone.utc)
            coord._last_api_poll_success = True
            coord._last_mail_scan = datetime.now(timezone.utc)
            coord._last_mail_scan_success = False
            coord._api_poll_idle = False
            self.assertEqual(last_poll.native_value, coord.last_api_poll)
            self.assertEqual(last_mail.native_value, coord.last_mail_scan)
            self.assertTrue(poll_ok.is_on)
            self.assertFalse(mail_ok.is_on)

    async def test_mail_entities_only_with_imap(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            entry = types.SimpleNamespace(
                entry_id="entry-id", title="DHL", async_on_unload=Mock()
            )
            for imap_cfg, expected in ((None, 1), ({"IMAP_HOST": "x"}, 2)):
                coord = self.make_coordinator(tmpdir, imap_cfg=imap_cfg)
                hass = types.SimpleNamespace(data={const.DOMAIN: {"entry-id": coord}})
                added = []
                await sensor.async_setup_entry(hass, entry, added.extend)
                self.assertEqual(len(added), expected)
                added = []
                await binary_sensor.async_setup_entry(hass, entry, added.extend)
                self.assertEqual(len(added), expected)


if __name__ == "__main__":
    unittest.main()
