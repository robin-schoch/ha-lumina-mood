"""Unit tests for Lumina Mood frontend registration, WS payload, and card asset."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CARD_JS = (
    ROOT / "custom_components" / "lumina_mood" / "frontend" / "lumina-mood-card.js"
)


def _ensure_ha_stubs() -> None:
    """Install minimal Home Assistant stubs if running outside full HA Core."""
    if "homeassistant.const" not in sys.modules:
        if "homeassistant" not in sys.modules:
            ha = types.ModuleType("homeassistant")
            ha.__path__ = []
            sys.modules["homeassistant"] = ha
        const = types.ModuleType("homeassistant.const")
        const.EVENT_COMPONENT_LOADED = "component_loaded"
        sys.modules["homeassistant.const"] = const
    else:
        const = sys.modules["homeassistant.const"]
        if not hasattr(const, "EVENT_COMPONENT_LOADED"):
            const.EVENT_COMPONENT_LOADED = "component_loaded"

    if "voluptuous" not in sys.modules:
        vol = types.ModuleType("voluptuous")
        vol.Required = lambda key, default=None: key
        sys.modules["voluptuous"] = vol

    if "homeassistant.core" not in sys.modules:
        core = types.ModuleType("homeassistant.core")
        core.Event = Any
        core.HomeAssistant = Any
        core.callback = lambda fn: fn
        sys.modules["homeassistant.core"] = core

    if "homeassistant.helpers" not in sys.modules:
        helpers = types.ModuleType("homeassistant.helpers")
        helpers.__path__ = []
        sys.modules["homeassistant.helpers"] = helpers

    if "homeassistant.helpers.area_registry" not in sys.modules:
        ar = types.ModuleType("homeassistant.helpers.area_registry")
        ar.async_get = lambda hass: hass.area_reg
        sys.modules["homeassistant.helpers.area_registry"] = ar

    if "homeassistant.helpers.device_registry" not in sys.modules:
        dr = types.ModuleType("homeassistant.helpers.device_registry")
        dr.async_get = lambda hass: hass.device_reg
        sys.modules["homeassistant.helpers.device_registry"] = dr

    if "homeassistant.helpers.entity_registry" not in sys.modules:
        er = types.ModuleType("homeassistant.helpers.entity_registry")
        er.EntityRegistry = Any
        er.async_get = lambda hass: hass.entity_reg
        er.async_entries_for_config_entry = (
            lambda reg, entry_id: reg.for_entry(entry_id)
        )
        sys.modules["homeassistant.helpers.entity_registry"] = er
    else:
        er = sys.modules["homeassistant.helpers.entity_registry"]
        if not hasattr(er, "async_entries_for_config_entry"):
            er.async_entries_for_config_entry = (
                lambda reg, entry_id: reg.entries_for_config_entry(entry_id)
            )


_ensure_ha_stubs()

from custom_components.lumina_mood import frontend as lm_frontend
from custom_components.lumina_mood.const import (
    DOMAIN,
    FRONTEND_SCRIPT_URL,
    FRONTEND_SCRIPT_VERSIONED_URL,
    MOODS_LIST,
    VERSION,
    WS_TYPE_GET_ROOMS,
)


@dataclass
class _FakeEnt:
    entity_id: str
    unique_id: str
    config_entry_id: str
    disabled_by: str | None = None


@dataclass
class _FakeDevice:
    id: str


@dataclass
class _FakeArea:
    id: str
    icon: str | None = None


class _FakeEntReg:
    def __init__(self, entries: list[_FakeEnt]) -> None:
        self._entries = entries

    def entries_for_config_entry(self, entry_id: str) -> list[_FakeEnt]:
        return [e for e in self._entries if e.config_entry_id == entry_id]

    def for_entry(self, entry_id: str) -> list[_FakeEnt]:
        return self.entries_for_config_entry(entry_id)


class _FakeDevReg:
    def __init__(self, devices: dict[tuple[tuple[str, str], ...], str]) -> None:
        self._devices = devices

    def async_get_device_by_identifier(
        self, identifier: tuple[str, str], config_entry_id: str
    ) -> _FakeDevice | None:
        dev_id = self._devices.get((identifier,))
        return _FakeDevice(id=dev_id) if dev_id else None

    def async_get_device(self, identifiers: set[tuple[str, str]]) -> _FakeDevice | None:
        key = tuple(sorted(identifiers))
        dev_id = self._devices.get(key)
        return _FakeDevice(id=dev_id) if dev_id else None


class _FakeAreaReg:
    def __init__(self, areas: dict[str, _FakeArea]) -> None:
        self._areas = areas

    def async_get_area(self, area_id: str) -> _FakeArea | None:
        return self._areas.get(area_id)


class _FakeBus:
    def __init__(self) -> None:
        self.listeners: dict[str, list[Any]] = {}

    def async_listen(self, event_type: str, listener: Any) -> Any:
        self.listeners.setdefault(event_type, []).append(listener)

        def _unsub() -> None:
            if listener in self.listeners.get(event_type, []):
                self.listeners[event_type].remove(listener)

        return _unsub

    def fire(self, event_type: str, data: dict[str, Any]) -> None:
        event = types.SimpleNamespace(data=data)
        for listener in list(self.listeners.get(event_type, [])):
            listener(event)


class _FakeHTTP:
    def __init__(self) -> None:
        self.static_paths: list[Any] = []

    async def async_register_static_paths(self, configs: list[Any]) -> None:
        await asyncio.sleep(0)
        self.static_paths.extend(configs)


class _FakeHass:
    def __init__(
        self,
        *,
        ent_reg: _FakeEntReg | None = None,
        dev_reg: _FakeDevReg | None = None,
        area_reg: _FakeAreaReg | None = None,
        http: _FakeHTTP | None = None,
    ) -> None:
        self.data: dict[str, Any] = {}
        self.bus = _FakeBus()
        self.http = http
        self.entity_reg = ent_reg or _FakeEntReg([])
        self.device_reg = dev_reg or _FakeDevReg({})
        self.area_reg = area_reg or _FakeAreaReg({})


class _FakeRoomController:
    def __init__(
        self, entry_id: str, room_name: str, area_ids: tuple[str, ...]
    ) -> None:
        self.entry_id = entry_id
        self.room_name = room_name
        self.area_ids = area_ids


class _FakeHubController:
    def __init__(self, entry_id: str, hub_name: str) -> None:
        self.entry_id = entry_id
        self.hub_name = hub_name


class TestFrontendBackend(unittest.TestCase):
    """Tests for build_rooms_payload and async_register_frontend."""

    def setUp(self) -> None:
        self._saved_modules: dict[str, Any] = {}
        for mod_name in (
            "homeassistant.components",
            "homeassistant.components.frontend",
            "homeassistant.components.http",
            "homeassistant.components.websocket_api",
        ):
            self._saved_modules[mod_name] = sys.modules.get(mod_name)

        self._orig_ar_get = sys.modules["homeassistant.helpers.area_registry"].async_get
        self._orig_dr_get = sys.modules["homeassistant.helpers.device_registry"].async_get
        self._orig_er_get = sys.modules["homeassistant.helpers.entity_registry"].async_get
        self._orig_er_entries = getattr(
            sys.modules["homeassistant.helpers.entity_registry"],
            "async_entries_for_config_entry",
            None,
        )

        sys.modules["homeassistant.helpers.area_registry"].async_get = (
            lambda hass: hass.area_reg
        )
        sys.modules["homeassistant.helpers.device_registry"].async_get = (
            lambda hass: hass.device_reg
        )
        sys.modules["homeassistant.helpers.entity_registry"].async_get = (
            lambda hass: hass.entity_reg
        )
        sys.modules["homeassistant.helpers.entity_registry"].async_entries_for_config_entry = (
            lambda reg, entry_id: reg.entries_for_config_entry(entry_id)
        )

    def tearDown(self) -> None:
        for mod_name, prev in self._saved_modules.items():
            if prev is None:
                sys.modules.pop(mod_name, None)
            else:
                sys.modules[mod_name] = prev

        sys.modules["homeassistant.helpers.area_registry"].async_get = self._orig_ar_get
        sys.modules["homeassistant.helpers.device_registry"].async_get = self._orig_dr_get
        sys.modules["homeassistant.helpers.entity_registry"].async_get = self._orig_er_get
        if self._orig_er_entries is not None:
            sys.modules["homeassistant.helpers.entity_registry"].async_entries_for_config_entry = (
                self._orig_er_entries
            )

    def _install_component_mocks(
        self,
    ) -> tuple[list[Any], list[str], str]:
        ws_registered: list[Any] = []
        extra_urls: list[str] = []
        extra_key = "frontend_extra_module_url"

        comp = types.ModuleType("homeassistant.components")
        comp.__path__ = []
        sys.modules["homeassistant.components"] = comp

        ws_mod = types.ModuleType("homeassistant.components.websocket_api")
        ws_mod.websocket_command = lambda schema: (lambda fn: fn)
        ws_mod.async_register_command = lambda hass, handler: ws_registered.append(
            handler
        )
        sys.modules["homeassistant.components.websocket_api"] = ws_mod

        http_mod = types.ModuleType("homeassistant.components.http")

        @dataclass
        class StaticPathConfig:
            url_path: str
            path: str
            cache_headers: bool = True

        http_mod.StaticPathConfig = StaticPathConfig
        sys.modules["homeassistant.components.http"] = http_mod

        fe_mod = types.ModuleType("homeassistant.components.frontend")
        fe_mod.DATA_EXTRA_MODULE_URL = extra_key
        fe_mod.add_extra_js_url = lambda hass, url: extra_urls.append(url)
        sys.modules["homeassistant.components.frontend"] = fe_mod

        return ws_registered, extra_urls, extra_key

    def test_build_rooms_payload_sorts_maps_and_skips_disabled(self) -> None:
        ent_reg = _FakeEntReg(
            [
                _FakeEnt("select.wk_mood", "wk_mood", "wk"),
                _FakeEnt("switch.wk_room_lights", "wk_room_lights", "wk"),
                _FakeEnt(
                    "sensor.wk_disabled", "wk_disabled", "wk", disabled_by="user"
                ),
                _FakeEnt("sensor.unrelated", "other_prefix", "wk"),
                _FakeEnt("select.an_mood", "an_mood", "an"),
                _FakeEnt("switch.hub_night", "hub_night_mode", "hub"),
                _FakeEnt("switch.hub_faker", "hub_faker_mode", "hub"),
                _FakeEnt("switch.hub_em", "hub_emergency_mode", "hub"),
            ]
        )
        dev_reg = _FakeDevReg(
            {
                ((DOMAIN, "wk"),): "dev_wk",
                ((DOMAIN, "an"),): "dev_an",
                ((DOMAIN, "hub"),): "dev_hub",
            }
        )
        area_reg = _FakeAreaReg(
            {
                "kuche": _FakeArea(id="kuche", icon=None),
                "esszimmer": _FakeArea(id="esszimmer", icon="mdi:table-chair"),
                "ankleide": _FakeArea(id="ankleide", icon="mdi:wardrobe-outline"),
            }
        )
        hass = _FakeHass(ent_reg=ent_reg, dev_reg=dev_reg, area_reg=area_reg)
        hass.data[DOMAIN] = {
            "hub": _FakeHubController("hub", "Lumina Home"),
            "controllers": {
                "wk": _FakeRoomController("wk", "Wohnküche", ("kuche", "esszimmer")),
                "an": _FakeRoomController("an", "Ankleide", ("ankleide",)),
            },
        }

        payload = lm_frontend.build_rooms_payload(hass)
        self.assertEqual(payload["version"], VERSION)
        self.assertEqual(payload["moods"], MOODS_LIST)
        self.assertEqual(
            payload["hub"],
            {
                "entry_id": "hub",
                "device_id": "dev_hub",
                "name": "Lumina Home",
                "entities": {
                    "night_mode": "switch.hub_night",
                    "faker_mode": "switch.hub_faker",
                    "emergency_mode": "switch.hub_em",
                },
            },
        )
        self.assertEqual([r["name"] for r in payload["rooms"]], ["Ankleide", "Wohnküche"])
        self.assertEqual(payload["rooms"][0]["icon"], "mdi:wardrobe-outline")
        self.assertEqual(payload["rooms"][1]["icon"], "mdi:table-chair")
        self.assertEqual(
            payload["rooms"][1]["entities"],
            {
                "mood": "select.wk_mood",
                "room_lights": "switch.wk_room_lights",
            },
        )

    def test_build_rooms_payload_without_hub(self) -> None:
        hass = _FakeHass()
        hass.data[DOMAIN] = {"hub": None, "controllers": {}}
        payload = lm_frontend.build_rooms_payload(hass)
        self.assertIsNone(payload["hub"])
        self.assertEqual(payload["rooms"], [])

    def test_async_register_frontend_idempotent(self) -> None:
        ws_registered, extra_urls, extra_key = self._install_component_mocks()
        http = _FakeHTTP()
        hass = _FakeHass(http=http)
        hass.data[extra_key] = object()

        asyncio.run(lm_frontend.async_register_frontend(hass))
        asyncio.run(lm_frontend.async_register_frontend(hass))

        self.assertEqual(len(ws_registered), 1)
        self.assertEqual(len(http.static_paths), 1)
        self.assertEqual(http.static_paths[0].url_path, FRONTEND_SCRIPT_URL)
        self.assertTrue(http.static_paths[0].path.endswith("lumina-mood-card.js"))
        self.assertEqual(extra_urls, [FRONTEND_SCRIPT_VERSIONED_URL])

    def test_async_register_frontend_concurrent_calls(self) -> None:
        ws_registered, extra_urls, extra_key = self._install_component_mocks()
        http = _FakeHTTP()
        hass = _FakeHass(http=http)
        hass.data[extra_key] = object()

        async def _run() -> None:
            await asyncio.gather(
                lm_frontend.async_register_frontend(hass),
                lm_frontend.async_register_frontend(hass),
                lm_frontend.async_register_frontend(hass),
            )

        asyncio.run(_run())
        self.assertEqual(len(ws_registered), 1)
        self.assertEqual(len(http.static_paths), 1)
        self.assertEqual(extra_urls, [FRONTEND_SCRIPT_VERSIONED_URL])

    def test_async_register_frontend_no_http_and_deferred_frontend(self) -> None:
        ws_registered, extra_urls, extra_key = self._install_component_mocks()
        hass = _FakeHass(http=None)

        asyncio.run(lm_frontend.async_register_frontend(hass))
        self.assertEqual(len(ws_registered), 1)
        self.assertEqual(extra_urls, [])

        # Calling again before frontend loads does not duplicate listener
        asyncio.run(lm_frontend.async_register_frontend(hass))
        self.assertEqual(len(hass.bus.listeners.get("component_loaded", [])), 1)

        # Unrelated component does not trigger registration
        hass.data[extra_key] = object()
        hass.bus.fire("component_loaded", {"component": "weather"})
        self.assertEqual(extra_urls, [])

        # When frontend finishes loading, extra JS URL registers once and unsubscribes
        hass.bus.fire("component_loaded", {"component": "frontend"})
        self.assertEqual(extra_urls, [FRONTEND_SCRIPT_VERSIONED_URL])
        self.assertEqual(hass.bus.listeners.get("component_loaded", []), [])

    def test_frontend_card_asset_integrity(self) -> None:
        self.assertTrue(CARD_JS.is_file(), f"Missing card asset: {CARD_JS}")
        src = CARD_JS.read_text(encoding="utf-8")
        for token in (
            WS_TYPE_GET_ROOMS,
            'customElements.define("lumina-mood-card"',
            'customElements.define("lumina-mood-card-editor"',
            "window.customCards",
            'type: "lumina-mood-card"',
            "getConfigElement()",
            "getStubConfig()",
            "getGridOptions()",
            "getCardSize()",
            "sensor-chips",
            "sensor-chip",
            "data-sensor-entity",
            "effective_brightness_pct",
            "natural_lux_maintaining_daylight",
            "hub-faker",
            "faker-banner",
            "faker_mode",
            "set_faker_mode",
        ):
            self.assertIn(token, src)

        node = shutil.which("node")
        if node is not None:
            result = subprocess.run(
                [node, "--check", str(CARD_JS)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                result.returncode, 0, f"node --check failed: {result.stderr}"
            )


if __name__ == "__main__":
    unittest.main()
