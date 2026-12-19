import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock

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


class ConfigFlow(Flow):
    def __init_subclass__(cls, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self):
        pass


class OptionsFlow(Flow):
    pass


class DataUpdateCoordinator:
    def __init__(self, hass, logger, name=None, update_interval=None):
        self.hass = hass
        self.name = name
        self.update_interval = update_interval
        self.data = {}


voluptuous = types.ModuleType("voluptuous")
voluptuous.Required = Required
voluptuous.Optional = Optional
voluptuous.Schema = Schema
sys.modules["voluptuous"] = voluptuous

config_entries = types.ModuleType("homeassistant.config_entries")
config_entries.ConfigFlow = ConfigFlow
config_entries.OptionsFlow = OptionsFlow
core = types.ModuleType("homeassistant.core")
core.callback = lambda function: function
core.HomeAssistant = object
homeassistant = types.ModuleType("homeassistant")
homeassistant.config_entries = config_entries
helpers = types.ModuleType("homeassistant.helpers")
update_coordinator = types.ModuleType("homeassistant.helpers.update_coordinator")
update_coordinator.DataUpdateCoordinator = DataUpdateCoordinator
update_coordinator.UpdateFailed = type("UpdateFailed", (Exception,), {})
sys.modules.update({
    "homeassistant": homeassistant,
    "homeassistant.config_entries": config_entries,
    "homeassistant.core": core,
    "homeassistant.helpers": helpers,
    "homeassistant.helpers.update_coordinator": update_coordinator,
})

package = types.ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package
const = importlib.import_module(f"{PACKAGE}.const")
config_flow = importlib.import_module(f"{PACKAGE}.config_flow")

api = types.ModuleType(f"{PACKAGE}.api")
api.DHLTrackingApi = type("DHLTrackingApi", (), {})
api.DHLTrackingAuthError = type("DHLTrackingAuthError", (Exception,), {})
sys.modules[f"{PACKAGE}.api"] = api
mailscan = types.ModuleType(f"{PACKAGE}.mailscan")
mailscan.fetch_new_numbers = Mock()
mailscan.merge_into_json = Mock()
sys.modules[f"{PACKAGE}.mailscan"] = mailscan
coordinator = importlib.import_module(f"{PACKAGE}.coordinator")


class TrackingNumberTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_numbers(self):
        self.assertEqual(
            config_flow._tracking_numbers(" 123, 456,123, , 789 "),
            ["123", "456", "789"],
        )
        self.assertEqual(config_flow._tracking_numbers(""), [])

    def test_options_input_preserves_secrets(self):
        current = {
            const.CONF_API_KEY: "old-api-key",
            const.CONF_IMAP_HOST: "imap.example.org",
            const.CONF_IMAP_PORT: 993,
            const.CONF_IMAP_USER: "user",
            const.CONF_IMAP_PASS: "old-password",
            const.CONF_IMAP_MAILBOX: "INBOX",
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


class OptionsFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = types.SimpleNamespace(
            entry_id="entry-id",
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
        )
        self.flow.hass = types.SimpleNamespace(config_entries=self.manager)

    async def test_form_does_not_expose_secrets(self):
        result = await self.flow.async_step_init()
        fields = {field.key: field for field in result["data_schema"].fields}
        self.assertIs(fields[const.CONF_API_KEY].default, UNDEFINED)
        self.assertIs(fields[const.CONF_IMAP_PASS].default, UNDEFINED)
        self.assertEqual(fields[const.CONF_TRACKING_NUMBERS].default, "123")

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
        self.manager.async_reload.assert_awaited_once_with("entry-id")
        self.assertEqual(result["type"], "create_entry")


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


if __name__ == "__main__":
    unittest.main()
