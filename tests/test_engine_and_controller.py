"""End-to-end async tests for LightArbitrator, LightEngine, Discovery, and RoomController."""

from __future__ import annotations

import asyncio
import sys
import time
import types
import unittest
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _install_ha_stubs() -> None:
    """Install minimal Home Assistant module stubs when HA core is not installed."""
    if "homeassistant" in sys.modules:
        return

    def _pkg(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        mod.__path__ = []
        sys.modules[name] = mod
        return mod

    def _mod(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        sys.modules[name] = mod
        return mod

    # Stub voluptuous if not installed
    if "voluptuous" not in sys.modules:
        vol = _mod("voluptuous")
        vol.Schema = lambda schema: schema
        vol.Optional = lambda key, default=None: key
        vol.Required = lambda key, default=None: key
        vol.In = lambda items: items
        vol.All = lambda *args: args
        vol.Coerce = lambda typ: typ
        vol.Range = lambda **kwargs: kwargs

    _pkg("homeassistant")
    _pkg("homeassistant.components")
    _pkg("homeassistant.helpers")
    _pkg("homeassistant.util")

    # homeassistant.const
    const = _mod("homeassistant.const")
    const.EVENT_COMPONENT_LOADED = "component_loaded"
    const.EVENT_HOMEASSISTANT_STARTED = "homeassistant_started"
    const.STATE_ON = "on"
    const.STATE_OFF = "off"
    const.ATTR_ENTITY_ID = "entity_id"
    const.ATTR_OPTION = "option"
    const.SERVICE_TURN_ON = "turn_on"
    const.SERVICE_TURN_OFF = "turn_off"
    const.SERVICE_SELECT_OPTION = "select_option"
    const.LIGHT_LUX = "lx"
    const.PERCENTAGE = "%"

    class Platform:
        BINARY_SENSOR = "binary_sensor"
        BUTTON = "button"
        NUMBER = "number"
        SELECT = "select"
        SENSOR = "sensor"
        SWITCH = "switch"

    const.Platform = Platform

    # homeassistant.core
    core = _mod("homeassistant.core")

    @dataclass
    class Context:
        id: str = field(default_factory=lambda: uuid.uuid4().hex)
        user_id: str | None = None

    @dataclass
    class Event:
        event_type: str
        data: dict[str, Any]
        context: Context = field(default_factory=Context)

    core.Context = Context
    core.Event = Event
    core.HomeAssistant = Any
    core.ServiceCall = Any
    core.CALLBACK_TYPE = Any
    core.callback = lambda fn: fn

    # homeassistant.helpers.config_validation
    cv = _mod("homeassistant.helpers.config_validation")
    cv.string = str
    cv.boolean = bool

    # homeassistant.helpers.discovery_flow
    df = _mod("homeassistant.helpers.discovery_flow")
    df.async_create_flow = lambda *args, **kwargs: None

    # homeassistant.config_entries
    ce = _mod("homeassistant.config_entries")
    ce.ConfigEntry = Any
    ce.SOURCE_INTEGRATION_DISCOVERY = "integration_discovery"

    # homeassistant.util.dt
    dt = _mod("homeassistant.util.dt")
    dt.now = lambda: datetime(2026, 6, 15, 20, 30, tzinfo=UTC)

    # homeassistant.components.*
    light = _mod("homeassistant.components.light")
    light.DOMAIN = "light"
    light.ATTR_BRIGHTNESS = "brightness"
    light.ATTR_COLOR_TEMP_KELVIN = "color_temp_kelvin"
    light.ATTR_RGB_COLOR = "rgb_color"
    light.ATTR_SUPPORTED_COLOR_MODES = "supported_color_modes"
    light.ATTR_TRANSITION = "transition"

    class ColorMode:
        COLOR_TEMP = "color_temp"
        RGB = "rgb"
        RGBW = "rgbw"
        RGBWW = "rgbww"
        HS = "hs"
        XY = "xy"
        BRIGHTNESS = "brightness"
        ONOFF = "onoff"

    light.ColorMode = ColorMode

    select = _mod("homeassistant.components.select")
    select.DOMAIN = "select"

    bs = _mod("homeassistant.components.binary_sensor")
    bs.DOMAIN = "binary_sensor"

    class BinarySensorDeviceClass:
        OCCUPANCY = "occupancy"
        MOTION = "motion"
        PRESENCE = "presence"
        DOOR = "door"
        LIGHT = "light"

    bs.BinarySensorDeviceClass = BinarySensorDeviceClass

    sensor = _mod("homeassistant.components.sensor")
    sensor.DOMAIN = "sensor"

    class SensorDeviceClass:
        ILLUMINANCE = "illuminance"

    sensor.SensorDeviceClass = SensorDeviceClass

    # homeassistant.helpers.*
    er = _mod("homeassistant.helpers.entity_registry")
    er.EVENT_ENTITY_REGISTRY_UPDATED = "entity_registry_updated"
    er.async_get = lambda hass: hass.entity_registry

    dr = _mod("homeassistant.helpers.device_registry")
    dr.EVENT_DEVICE_REGISTRY_UPDATED = "device_registry_updated"
    dr.async_get = lambda hass: hass.device_registry

    ar = _mod("homeassistant.helpers.area_registry")
    ar.async_get = lambda hass: hass.area_registry

    lr = _mod("homeassistant.helpers.label_registry")
    lr.EVENT_LABEL_REGISTRY_UPDATED = "label_registry_updated"
    lr.async_get = lambda hass: hass.label_registry

    ev = _mod("homeassistant.helpers.event")

    def _track_state(hass, entity_ids, action):
        ids = [entity_ids] if isinstance(entity_ids, str) else list(entity_ids)
        return hass.add_state_listener(ids, action)

    def _call_later(hass, delay, action):
        return hass.add_timer(delay, action)

    def _track_interval(hass, action, interval):
        return hass.add_interval(interval, action)

    ev.async_track_state_change_event = _track_state
    ev.async_call_later = _call_later
    ev.async_track_time_interval = _track_interval

    storage = _mod("homeassistant.helpers.storage")

    class FakeStore:
        def __init__(self, hass, version, key):
            self._hass = hass
            self._key = key

        async def async_load(self):
            return self._hass.storage.get(self._key)

        async def async_save(self, data):
            self._hass.storage[self._key] = data

    storage.Store = FakeStore


_install_ha_stubs()

from homeassistant.core import Context, Event

from custom_components.lumina_mood.const import (
    CONF_AREA_ID,
    CONF_AREA_IDS,
    CONF_ENTRY_TYPE,
    CONF_EXTRA_EMERGENCY_LIGHTS,
    CONF_FAKER_EXCLUDED_AREAS,
    CONF_NAME,
    CONF_TV_OFF_LIGHTS,
    ENTRY_TYPE_HUB,
    HUB_STATUS_EMERGENCY,
    HUB_STATUS_FAKER,
    HUB_STATUS_NIGHT,
    HUB_STATUS_NORMAL,
    HUB_STATUS_PAUSED,
    MOOD_AUTO,
    MOOD_CLEAN,
    MOOD_COOK,
    MOOD_DAY,
    MOOD_DINNER,
    MOOD_MOVIE,
    MOOD_NIGHT,
    MOOD_RELAX,
    STATE_COOLDOWN,
    STATE_EMERGENCY,
    STATE_FAKER,
    STATE_MANUAL_OVERRIDE,
    STATE_OFF,
    STATE_ON,
    STATE_SNOOZED,
    STATE_SUPPRESSED_DAYLIGHT,
)
from custom_components.lumina_mood.controller import RoomController
from custom_components.lumina_mood.discovery import (
    classify_light_role,
    discover_area_devices,
    discover_areas_devices,
    get_areas_title,
)
from custom_components.lumina_mood.hub import HubController
from custom_components.lumina_mood.light_engine import (
    LightArbitrator,
    build_turn_on_payload,
)
from custom_components.lumina_mood.moods import LightTarget


@dataclass
class FakeState:
    entity_id: str
    state: str
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class FakeEntityEntry:
    entity_id: str
    domain: str
    area_id: str | None = None
    device_id: str | None = None
    device_class: str | None = None
    original_device_class: str | None = None
    name: str | None = None
    original_name: str | None = None
    platform: str = "hue"
    disabled_by: str | None = None
    hidden_by: str | None = None
    labels: set[str] = field(default_factory=set)


@dataclass
class FakeDeviceEntry:
    id: str
    area_id: str | None = None
    labels: set[str] = field(default_factory=set)


@dataclass
class FakeAreaEntry:
    id: str
    name: str
    labels: set[str] = field(default_factory=set)


@dataclass
class FakeLabelEntry:
    label_id: str
    name: str


class FakeRegistry:
    def __init__(self) -> None:
        self.entities: dict[str, FakeEntityEntry] = {}
        self.devices: dict[str, FakeDeviceEntry] = {}
        self.areas: dict[str, FakeAreaEntry] = {}
        self.labels: dict[str, FakeLabelEntry] = {}

    def async_get_area(self, area_id: str) -> FakeAreaEntry | None:
        return self.areas.get(area_id)

    def async_get_label(self, label_id: str) -> FakeLabelEntry | None:
        return self.labels.get(label_id)


class FakeStates:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self._states: dict[str, FakeState] = {}

    def get(self, entity_id: str) -> FakeState | None:
        return self._states.get(entity_id)

    def async_entity_ids(self, domain: str | None = None) -> list[str]:
        if domain is None:
            return list(self._states)
        prefix = f"{domain}."
        return [eid for eid in self._states if eid.startswith(prefix)]

    def set(
        self,
        entity_id: str,
        state: str,
        attributes: dict[str, Any] | None = None,
        *,
        context: Context | None = None,
        fire: bool = True,
    ) -> None:
        old_state = self._states.get(entity_id)
        new_state = FakeState(entity_id, state, dict(attributes or {}))
        self._states[entity_id] = new_state
        if fire:
            self._hass.dispatch_state(entity_id, old_state, new_state, context or Context())


class FakeServices:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self.calls: list[tuple[str, str, dict[str, Any], Context | None]] = []

    async def async_call(
        self,
        domain: str,
        service: str,
        service_data: dict[str, Any],
        context: Context | None = None,
    ) -> None:
        self.calls.append((domain, service, dict(service_data), context))
        eid = service_data.get("entity_id")
        if domain == "light" and isinstance(eid, str):
            existing = self._hass.states.get(eid)
            attrs = dict(existing.attributes) if existing else {}
            if service == "turn_on":
                if "brightness" in service_data:
                    attrs["brightness"] = service_data["brightness"]
                if "color_temp_kelvin" in service_data:
                    attrs["color_temp_kelvin"] = service_data["color_temp_kelvin"]
                self._hass.states.set(eid, "on", attrs, context=context)
            elif service == "turn_off":
                self._hass.states.set(eid, "off", attrs, context=context)
        elif domain == "select" and service == "select_option" and isinstance(eid, str):
            existing = self._hass.states.get(eid)
            attrs = dict(existing.attributes) if existing else {}
            self._hass.states.set(eid, service_data["option"], attrs, context=context)


class FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self._listeners: list[tuple[str, Any]] = []

    def async_fire(self, event_type: str, event_data: dict[str, Any]) -> None:
        self.events.append((event_type, dict(event_data)))
        event = Event(event_type, dict(event_data))
        for et, cb in list(self._listeners):
            if et == event_type:
                cb(event)

    def async_listen(self, event_type: str, callback_fn: Any):
        pair = (event_type, callback_fn)
        self._listeners.append(pair)
        return lambda: self._listeners.remove(pair) if pair in self._listeners else None

    def async_listen_once(self, event_type: str, callback_fn: Any):
        def _once(event: Any) -> None:
            if pair in self._listeners:
                self._listeners.remove(pair)
            callback_fn(event)

        pair = (event_type, _once)
        self._listeners.append(pair)
        return lambda: self._listeners.remove(pair) if pair in self._listeners else None


class FakeHass:
    def __init__(self, *, is_running: bool = True) -> None:
        self.is_running = is_running
        self.states = FakeStates(self)
        self.services = FakeServices(self)
        self.bus = FakeBus()
        self.storage: dict[str, Any] = {}
        self.entity_registry = FakeRegistry()
        self.device_registry = FakeRegistry()
        self.area_registry = FakeRegistry()
        self.label_registry = FakeRegistry()
        self._state_listeners: list[tuple[set[str], Any]] = []
        self.pending_timers: list[tuple[float, Any]] = []
        self._tasks: list[asyncio.Task[Any]] = []

    def add_state_listener(self, entity_ids: list[str], fn: Any):
        entry = (set(entity_ids), fn)
        self._state_listeners.append(entry)
        return lambda: self._state_listeners.remove(entry) if entry in self._state_listeners else None

    def add_timer(self, delay: float | timedelta, fn: Any):
        secs = delay.total_seconds() if isinstance(delay, timedelta) else float(delay)
        item = (secs, fn)
        self.pending_timers.append(item)
        return lambda: self.pending_timers.remove(item) if item in self.pending_timers else None

    def add_interval(self, interval: timedelta, fn: Any):
        return lambda: None

    def async_create_task(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._tasks.append(task)
        return task

    async def flush_tasks(self) -> None:
        while self._tasks:
            batch = list(self._tasks)
            self._tasks.clear()
            await asyncio.gather(*batch)

    def dispatch_state(
        self,
        entity_id: str,
        old_state: FakeState | None,
        new_state: FakeState,
        context: Context,
    ) -> None:
        event = Event(
            "state_changed",
            {"entity_id": entity_id, "old_state": old_state, "new_state": new_state},
            context=context,
        )
        for ids, fn in list(self._state_listeners):
            if entity_id in ids:
                fn(event)


@dataclass
class FakeConfigEntry:
    entry_id: str
    title: str
    data: dict[str, Any]
    options: dict[str, Any] = field(default_factory=dict)


class TestEngineAndController(unittest.IsolatedAsyncioTestCase):
    """End-to-end tests for zero-click discovery, arbitration, and room automation."""

    def test_light_role_auto_classification(self) -> None:
        self.assertEqual(
            classify_light_role("light.living_ceiling", "Living Ceiling"), "primary"
        )
        self.assertEqual(
            classify_light_role("light.sofa_floor_lamp", "Sofa Floor Lamp"), "secondary"
        )
        self.assertEqual(
            classify_light_role("light.tv_lightstrip", "TV Lightstrip"), "accent"
        )
        self.assertEqual(
            classify_light_role("light.mystery_bulb", "Mystery", has_gradient_select=True),
            "accent",
        )

    def test_zero_click_area_discovery(self) -> None:
        hass = FakeHass()
        hass.area_registry.areas["living"] = FakeAreaEntry("living", "Living Room")
        hass.device_registry.devices["dev_epl"] = FakeDeviceEntry("dev_epl", "living")

        hass.entity_registry.entities = {
            "binary_sensor.epl_occupancy": FakeEntityEntry(
                "binary_sensor.epl_occupancy",
                "binary_sensor",
                device_id="dev_epl",
                device_class="occupancy",
            ),
            "sensor.epl_lux": FakeEntityEntry(
                "sensor.epl_lux",
                "sensor",
                device_id="dev_epl",
                device_class="illuminance",
            ),
            "light.living_ceiling": FakeEntityEntry(
                "light.living_ceiling", "light", area_id="living", original_name="Ceiling"
            ),
            "light.living_table_lamp": FakeEntityEntry(
                "light.living_table_lamp", "light", area_id="living", original_name="Table Lamp"
            ),
            "light.living_signe": FakeEntityEntry(
                "light.living_signe", "light", area_id="living", original_name="Signe"
            ),
            "select.living_signe_gradient_scene": FakeEntityEntry(
                "select.living_signe_gradient_scene", "select", area_id="living"
            ),
            "media_player.living_apple_tv": FakeEntityEntry(
                "media_player.living_apple_tv", "media_player", area_id="living", original_name="Apple TV"
            ),
            "media_player.living_sonos": FakeEntityEntry(
                "media_player.living_sonos", "media_player", area_id="living", original_name="Sonos Speaker"
            ),
        }
        hass.states.set("weather.forecast_home", "partlycloudy", {"cloud_coverage": 45}, fire=False)

        devices = discover_area_devices(hass, "living")
        self.assertEqual(devices.occupancy_sensors, ("binary_sensor.epl_occupancy",))
        self.assertEqual(devices.illuminance_sensors, ("sensor.epl_lux",))
        self.assertEqual(devices.primary_lights, ("light.living_ceiling",))
        self.assertEqual(devices.secondary_lights, ("light.living_table_lamp",))
        self.assertEqual(devices.accent_lights, ("light.living_signe",))
        self.assertEqual(devices.media_players, ("media_player.living_apple_tv",))
        self.assertEqual(devices.weather_entity, "weather.forecast_home")

    def test_capability_aware_light_payloads(self) -> None:
        hass = FakeHass()
        hass.states.set(
            "light.ct_bulb",
            "off",
            {
                "supported_color_modes": ["color_temp", "xy"],
                "min_color_temp_kelvin": 2200,
                "max_color_temp_kelvin": 6500,
            },
            fire=False,
        )
        hass.states.set(
            "light.rgb_only",
            "off",
            {"supported_color_modes": ["rgb"]},
            fire=False,
        )
        hass.states.set(
            "light.dimmer_only",
            "off",
            {"supported_color_modes": ["brightness"]},
            fire=False,
        )
        hass.states.set(
            "light.relay_only",
            "off",
            {"supported_color_modes": ["onoff"]},
            fire=False,
        )

        target = LightTarget(brightness_pct=80, color_temp_kelvin=2000, rgb_color=(255, 160, 80))

        ct_payload = build_turn_on_payload(hass, "light.ct_bulb", target)
        self.assertEqual(ct_payload["color_temp_kelvin"], 2200)  # clamped to min
        self.assertNotIn("rgb_color", ct_payload)

        rgb_payload = build_turn_on_payload(hass, "light.rgb_only", target)
        self.assertEqual(rgb_payload["rgb_color"], [255, 160, 80])
        self.assertNotIn("color_temp_kelvin", rgb_payload)

        dim_payload = build_turn_on_payload(hass, "light.dimmer_only", target)
        self.assertIn("brightness", dim_payload)
        self.assertNotIn("rgb_color", dim_payload)
        self.assertNotIn("color_temp_kelvin", dim_payload)

        relay_payload = build_turn_on_payload(hass, "light.relay_only", target)
        self.assertEqual(relay_payload, {"entity_id": "light.relay_only"})

    def test_shared_light_arbitrator_reference_counting(self) -> None:
        arb = LightArbitrator()
        arb.claim("room_a", "light.hallway")
        arb.claim("room_b", "light.hallway")
        self.assertEqual(arb.active_owners("light.hallway"), frozenset({"room_a", "room_b"}))

        # Room A releases -> light must stay ON for Room B
        self.assertFalse(arb.release("room_a", "light.hallway"))
        self.assertEqual(arb.active_owners("light.hallway"), frozenset({"room_b"}))

        # Room B releases -> light may now turn OFF
        self.assertTrue(arb.release("room_b", "light.hallway"))
        self.assertEqual(arb.active_owners("light.hallway"), frozenset())

    async def test_controller_occupancy_cooldown_and_manual_override(self) -> None:
        hass = FakeHass()
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Kitchen")
        hass.entity_registry.entities = {
            "binary_sensor.kitchen_occ": FakeEntityEntry(
                "binary_sensor.kitchen_occ", "binary_sensor", area_id="kitchen", device_class="occupancy"
            ),
            "sensor.kitchen_lux": FakeEntityEntry(
                "sensor.kitchen_lux", "sensor", area_id="kitchen", device_class="illuminance"
            ),
            "light.kitchen_main": FakeEntityEntry(
                "light.kitchen_main", "light", area_id="kitchen", original_name="Kitchen Ceiling"
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -10.0}, fire=False)
        hass.states.set("weather.home", "cloudy", {"cloud_coverage": 90}, fire=False)
        hass.states.set("binary_sensor.kitchen_occ", "off", fire=False)
        hass.states.set("sensor.kitchen_lux", "15", fire=False)
        hass.states.set(
            "light.kitchen_main",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )

        entry = FakeConfigEntry(
            entry_id="entry_kitchen",
            title="Kitchen",
            data={CONF_AREA_ID: "kitchen", CONF_NAME: "Kitchen"},
        )
        arb = LightArbitrator()
        ctrl = RoomController(hass, entry, arb)
        await ctrl.async_start()

        # 1. Person enters dark kitchen -> lights turn ON immediately
        hass.states.set("binary_sensor.kitchen_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.kitchen_main").state, "on")

        # 2. Weather report suddenly flips to sunny -> lights must NOT turn off!
        hass.states.set("weather.home", "sunny", {"cloud_coverage": 0})
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.kitchen_main").state, "on")

        # 3. Human flips wall switch OFF -> enters manual override & stays OFF even on re-motion!
        hass.states.set("light.kitchen_main", "off", context=Context())
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_MANUAL_OVERRIDE)
        self.assertTrue(ctrl.is_manual_override)

        # Resume auto clears override and restores lighting while occupied
        await ctrl.async_resume_auto()
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertFalse(ctrl.is_manual_override)

        # 4. Person leaves -> hold timer fires -> cooldown -> off
        hass.states.set("binary_sensor.kitchen_occ", "off")
        await hass.flush_tasks()
        # Fire hold timer
        hold_timers = [fn for secs, fn in hass.pending_timers if secs == ctrl.occupancy_hold_seconds]
        self.assertTrue(hold_timers)
        hold_timers[0](datetime.now(UTC))
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_COOLDOWN)

        # Fire cooldown timer
        cd_timers = [fn for secs, fn in hass.pending_timers if secs == ctrl.cooldown_seconds]
        self.assertTrue(cd_timers)
        cd_timers[0](datetime.now(UTC))
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_OFF)
        self.assertEqual(hass.states.get("light.kitchen_main").state, "off")

        # 5. Snooze blocks motion triggers
        await ctrl.async_snooze(minutes=60)
        self.assertEqual(ctrl.room_state, STATE_SNOOZED)
        hass.states.set("binary_sensor.kitchen_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_SNOOZED)
        self.assertEqual(hass.states.get("light.kitchen_main").state, "off")

        await ctrl.async_stop()

    async def test_auto_movie_triggers_on_video_and_ignores_music(self) -> None:
        hass = FakeHass()
        hass.area_registry.areas["lounge"] = FakeAreaEntry("lounge", "Lounge")
        hass.entity_registry.entities = {
            "binary_sensor.lounge_occ": FakeEntityEntry(
                "binary_sensor.lounge_occ", "binary_sensor", area_id="lounge", device_class="occupancy"
            ),
            "light.lounge_ceiling": FakeEntityEntry(
                "light.lounge_ceiling", "light", area_id="lounge", original_name="Ceiling"
            ),
            "light.lounge_lamp": FakeEntityEntry(
                "light.lounge_lamp", "light", area_id="lounge", original_name="Floor Lamp"
            ),
            "media_player.lounge_tv": FakeEntityEntry(
                "media_player.lounge_tv", "media_player", area_id="lounge", original_name="Lounge TV"
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -8.0}, fire=False)
        hass.states.set("binary_sensor.lounge_occ", "on", fire=False)
        hass.states.set("light.lounge_ceiling", "off", {"supported_color_modes": ["color_temp"]}, fire=False)
        hass.states.set("light.lounge_lamp", "off", {"supported_color_modes": ["color_temp"]}, fire=False)
        hass.states.set("media_player.lounge_tv", "idle", fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_lounge",
            title="Lounge",
            data={CONF_AREA_ID: "lounge", CONF_NAME: "Lounge"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()
        await ctrl.async_manual_turn_on()
        self.assertEqual(ctrl.mood, MOOD_AUTO)

        # Music playback on TV does NOT switch to movie mood
        hass.states.set("media_player.lounge_tv", "playing", {"media_content_type": "music"})
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_AUTO)

        # Video playback DOES switch to movie mood (turning ceiling off, lamp dim)
        hass.states.set("media_player.lounge_tv", "playing", {"media_content_type": "movie"})
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_MOVIE)
        self.assertEqual(hass.states.get("light.lounge_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.lounge_lamp").state, "on")

        # Pausing restores previous mood (`auto`)
        hass.states.set("media_player.lounge_tv", "paused")
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_AUTO)

        await ctrl.async_stop()

    async def test_multi_area_open_plan_kitchen_and_dining_room(self) -> None:
        """One controller seamlessly merges sensors and lights across Kitchen + Dining Room."""
        hass = FakeHass()
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Kitchen")
        hass.area_registry.areas["dining"] = FakeAreaEntry("dining", "Dining Room")
        hass.entity_registry.entities = {
            "binary_sensor.kitchen_occ": FakeEntityEntry(
                "binary_sensor.kitchen_occ",
                "binary_sensor",
                area_id="kitchen",
                device_class="occupancy",
            ),
            "binary_sensor.dining_occ": FakeEntityEntry(
                "binary_sensor.dining_occ",
                "binary_sensor",
                area_id="dining",
                device_class="motion",
            ),
            "sensor.kitchen_lux": FakeEntityEntry(
                "sensor.kitchen_lux", "sensor", area_id="kitchen", device_class="illuminance"
            ),
            "light.kitchen_spots": FakeEntityEntry(
                "light.kitchen_spots", "light", area_id="kitchen", original_name="Kitchen Spots"
            ),
            "light.dining_pendant": FakeEntityEntry(
                "light.dining_pendant", "light", area_id="dining", original_name="Dining Pendant"
            ),
            "light.dining_table_lamp": FakeEntityEntry(
                "light.dining_table_lamp", "light", area_id="dining", original_name="Sideboard Lamp"
            ),
            "light.kitchen_cabinet_strip": FakeEntityEntry(
                "light.kitchen_cabinet_strip",
                "light",
                area_id="kitchen",
                original_name="Under Cabinet Strip",
            ),
        }

        self.assertEqual(
            get_areas_title(hass, ["kitchen", "dining"]),
            "Kitchen & Dining Room",
        )
        merged = discover_areas_devices(hass, ["kitchen", "dining"])
        self.assertEqual(
            merged.occupancy_sensors,
            ("binary_sensor.dining_occ", "binary_sensor.kitchen_occ"),
        )
        self.assertEqual(
            merged.primary_lights,
            ("light.dining_pendant", "light.kitchen_spots"),
        )
        self.assertEqual(merged.secondary_lights, ("light.dining_table_lamp",))
        self.assertEqual(merged.accent_lights, ("light.kitchen_cabinet_strip",))

        hass.states.set("sun.sun", "below_horizon", {"elevation": -12.0}, fire=False)
        hass.states.set("sensor.kitchen_lux", "10", fire=False)
        hass.states.set("binary_sensor.kitchen_occ", "off", fire=False)
        hass.states.set("binary_sensor.dining_occ", "off", fire=False)
        for lid in merged.all_lights:
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_open_plan",
            title="Kitchen & Dining Room",
            data={
                CONF_AREA_IDS: ["kitchen", "dining"],
                CONF_NAME: "Kitchen & Dining Room",
            },
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()

        # Motion in Dining Room lights up BOTH Kitchen and Dining Room together
        hass.states.set("binary_sensor.dining_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)
        for lid in merged.all_lights:
            self.assertEqual(hass.states.get(lid).state, "on")

        # Person walks into Kitchen while Dining clears -> stays ON (logical OR)!
        hass.states.set("binary_sensor.kitchen_occ", "on")
        hass.states.set("binary_sensor.dining_occ", "off")
        await hass.flush_tasks()
        self.assertTrue(ctrl.is_occupied)
        self.assertEqual(ctrl.room_state, STATE_ON)

        await ctrl.async_stop()

    async def test_ha_labels_override_light_roles_and_exclude_entities(self) -> None:
        """HA Labels override name heuristics for lights and skip ignored entities."""
        hass = FakeHass()
        hass.area_registry.areas["office"] = FakeAreaEntry("office", "Office")
        hass.label_registry.labels = {
            "lbl_acc": FakeLabelEntry("lbl_acc", "Lumina Accent"),
            "lbl_pri": FakeLabelEntry("lbl_pri", "Lumina Primary"),
            "lbl_ign": FakeLabelEntry("lbl_ign", "Lumina Ignore"),
        }
        hass.device_registry.devices["dev_lamp"] = FakeDeviceEntry(
            "dev_lamp", "office", labels={"lbl_pri"}
        )
        hass.entity_registry.entities = {
            # Normally primary by name, forced to accent via entity label
            "light.office_ceiling": FakeEntityEntry(
                "light.office_ceiling",
                "light",
                area_id="office",
                original_name="Ceiling",
                labels={"lbl_acc"},
            ),
            # Normally secondary by keyword ("lamp"), forced to primary via device label
            "light.office_desk_lamp": FakeEntityEntry(
                "light.office_desk_lamp",
                "light",
                device_id="dev_lamp",
                original_name="Desk Lamp",
            ),
            # Excluded via label
            "light.office_printer_led": FakeEntityEntry(
                "light.office_printer_led",
                "light",
                area_id="office",
                original_name="Printer Light",
                labels={"lbl_ign"},
            ),
            # Room entry door (discovered) vs balcony door (ignored via label)
            "binary_sensor.office_door": FakeEntityEntry(
                "binary_sensor.office_door",
                "binary_sensor",
                area_id="office",
                device_class="door",
            ),
            "binary_sensor.office_balcony_door": FakeEntityEntry(
                "binary_sensor.office_balcony_door",
                "binary_sensor",
                area_id="office",
                device_class="door",
                labels={"lbl_ign"},
            ),
        }

        discovered = discover_areas_devices(hass, ["office"])
        self.assertEqual(discovered.primary_lights, ("light.office_desk_lamp",))
        self.assertEqual(discovered.accent_lights, ("light.office_ceiling",))
        self.assertEqual(discovered.excluded_lights, ("light.office_printer_led",))
        self.assertEqual(discovered.door_sensors, ("binary_sensor.office_door",))
        self.assertIn("label:", discovered.light_reasons["light.office_ceiling"])
        self.assertIn("label:", discovered.light_reasons["light.office_desk_lamp"])

    async def test_door_sensor_triggers_entry_on_open_and_ignores_close(self) -> None:
        """Opening a door turns lights ON immediately; closing does NOT turn them OFF."""
        hass = FakeHass()
        hass.area_registry.areas["bath"] = FakeAreaEntry("bath", "Bathroom")
        hass.entity_registry.entities = {
            "binary_sensor.bath_occ": FakeEntityEntry(
                "binary_sensor.bath_occ",
                "binary_sensor",
                area_id="bath",
                device_class="occupancy",
            ),
            "binary_sensor.bath_door": FakeEntityEntry(
                "binary_sensor.bath_door",
                "binary_sensor",
                area_id="bath",
                device_class="door",
            ),
            "light.bath_mirror": FakeEntityEntry(
                "light.bath_mirror",
                "light",
                area_id="bath",
                original_name="Mirror Light",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.bath_occ", "off", fire=False)
        hass.states.set("binary_sensor.bath_door", "off", fire=False)
        hass.states.set(
            "light.bath_mirror",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )

        entry = FakeConfigEntry(
            entry_id="entry_bath",
            title="Bathroom",
            data={CONF_AREA_IDS: ["bath"], CONF_NAME: "Bathroom"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()

        # 1. Door opens (off -> on) BEFORE occupancy fires -> lights turn ON instantly!
        hass.states.set("binary_sensor.bath_door", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.bath_mirror").state, "on")
        # Hold timer should be started since occupancy hasn't fired yet
        self.assertTrue(
            any(secs == ctrl.occupancy_hold_seconds for secs, _ in hass.pending_timers)
        )

        # 2. Door closes behind person (on -> off) -> lights MUST stay ON!
        hass.states.set("binary_sensor.bath_door", "off")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.bath_mirror").state, "on")

        # 3. Diagnostic attributes clearly list door_sensors and light_classification
        attrs = ctrl.diagnostic_attributes
        self.assertEqual(attrs["door_sensors"], ["binary_sensor.bath_door"])
        self.assertIn("light.bath_mirror", attrs["light_classification"])

        await ctrl.async_stop()

    async def test_registry_event_storm_is_filtered_and_debounced(self) -> None:
        """500 burst entity_registry_updated events must NEVER run synchronous scans."""
        hass = FakeHass(is_running=False)
        hass.area_registry.areas["hall"] = FakeAreaEntry("hall", "Hall")
        hass.entity_registry.entities = {
            "light.hall_main": FakeEntityEntry(
                "light.hall_main", "light", area_id="hall", original_name="Hall"
            ),
        }
        entry = FakeConfigEntry(
            entry_id="entry_hall",
            title="Hall",
            data={CONF_AREA_IDS: ["hall"], CONF_NAME: "Hall"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        refresh_calls = 0
        orig_refresh = ctrl._refresh_devices

        def _counted_refresh() -> None:
            nonlocal refresh_calls
            refresh_calls += 1
            orig_refresh()

        ctrl._refresh_devices = _counted_refresh  # type: ignore[method-assign]
        await ctrl.async_start()
        self.assertEqual(refresh_calls, 1)  # Only initial startup scan

        # During HA boot (before homeassistant_started), 500 registry events do NOTHING
        for i in range(500):
            hass.bus.async_fire(
                "entity_registry_updated",
                {"action": "create", "entity_id": f"light.boot_bulb_{i}"},
            )
        self.assertEqual(refresh_calls, 1)
        self.assertEqual(len(hass.pending_timers), 0)

        # Once HA finishes starting, one single debounced refresh is scheduled
        hass.is_running = True
        hass.bus.async_fire("homeassistant_started", {})
        self.assertEqual(refresh_calls, 1)  # Still debounced, not synchronous!

        # Even a 500-event post-boot burst (e.g. Zigbee2MQTT reload) coalesces to 1 timer!
        for i in range(500):
            hass.bus.async_fire(
                "entity_registry_updated",
                {
                    "action": "update",
                    "entity_id": f"light.z2m_{i}",
                    "changes": {"area_id": "hall"},
                },
            )
        self.assertEqual(refresh_calls, 1)
        debounce_timers = [fn for secs, fn in hass.pending_timers if secs == 2.0]
        self.assertEqual(len(debounce_timers), 1)

        # Fire the single coalesced debounce timer -> exactly 1 refresh!
        debounce_timers[0](datetime.now(UTC))
        self.assertEqual(refresh_calls, 2)

        await ctrl.async_stop()

    async def test_no_night_label_and_night_primary_suppression(self) -> None:
        """`lumina_no_night` stays guaranteed OFF at night; primary stays off when ambient exists."""
        hass = FakeHass()
        hass.area_registry.areas["bedroom"] = FakeAreaEntry("bedroom", "Bedroom")
        hass.label_registry.labels = {
            "lbl_no_night": FakeLabelEntry("lbl_no_night", "Lumina No Night"),
        }
        hass.entity_registry.entities = {
            "binary_sensor.bed_occ": FakeEntityEntry(
                "binary_sensor.bed_occ", "binary_sensor", area_id="bedroom", device_class="occupancy"
            ),
            "light.bed_ceiling": FakeEntityEntry(
                "light.bed_ceiling", "light", area_id="bedroom", original_name="Bedroom Ceiling"
            ),
            "light.bed_bright_lamp": FakeEntityEntry(
                "light.bed_bright_lamp",
                "light",
                area_id="bedroom",
                original_name="Desk Lamp",
                labels={"lbl_no_night"},
            ),
            "light.bed_night_strip": FakeEntityEntry(
                "light.bed_night_strip", "light", area_id="bedroom", original_name="Bed Strip"
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.bed_occ", "off", fire=False)
        for lid in ("light.bed_ceiling", "light.bed_bright_lamp", "light.bed_night_strip"):
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_bedroom",
            title="Bedroom",
            data={CONF_AREA_IDS: ["bedroom"], CONF_NAME: "Bedroom"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()
        self.assertEqual(ctrl.devices.no_night_lights, ("light.bed_bright_lamp",))

        # 1. In DAY mood, ALL lights turn on (including the `lumina_no_night` lamp)
        await ctrl.async_set_mood(MOOD_DAY)
        hass.states.set("binary_sensor.bed_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.bed_bright_lamp").state, "on")
        self.assertEqual(hass.states.get("light.bed_night_strip").state, "on")

        # 2. Switch to NIGHT mood -> `lumina_no_night` lamp AND overhead primary turn OFF,
        # while soft accent bed strip stays ON!
        await ctrl.async_set_mood(MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_bright_lamp").state, "off")
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.bed_night_strip").state, "on")

        await ctrl.async_stop()

    async def test_single_no_night_light_stays_off_in_night_mode(self) -> None:
        """A single non-dimmable ceiling light tagged `lumina_no_night` NEVER turns on at night."""
        hass = FakeHass()
        hass.area_registry.areas["closet"] = FakeAreaEntry("closet", "Ankleide")
        hass.label_registry.labels = {
            "lbl_day_only": FakeLabelEntry("lbl_day_only", "lumina_no_night"),
        }
        hass.entity_registry.entities = {
            "binary_sensor.closet_occ": FakeEntityEntry(
                "binary_sensor.closet_occ", "binary_sensor", area_id="closet", device_class="occupancy"
            ),
            "light.closet_relay": FakeEntityEntry(
                "light.closet_relay",
                "light",
                area_id="closet",
                original_name="Ankleide Decke",
                labels={"lbl_day_only"},
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.closet_occ", "off", fire=False)
        hass.states.set(
            "light.closet_relay", "off", {"supported_color_modes": ["onoff"]}, fire=False
        )

        entry = FakeConfigEntry(
            entry_id="entry_closet",
            title="Ankleide",
            data={CONF_AREA_IDS: ["closet"], CONF_NAME: "Ankleide"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()
        await ctrl.async_set_mood(MOOD_NIGHT)

        hass.states.set("binary_sensor.closet_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.closet_relay").state, "off")

        await ctrl.async_stop()

    async def test_area_level_no_night_label_blocks_entire_bedroom_at_night(self) -> None:
        """Tagging the Bedroom Area `lumina_no_night` keeps all bedroom lights OFF at night."""
        hass = FakeHass()
        hass.label_registry.labels = {
            "lbl_no_night": FakeLabelEntry("lbl_no_night", "Lumina No Night"),
            "lbl_allow_night": FakeLabelEntry("lbl_allow_night", "Lumina Allow Night"),
        }
        hass.area_registry.areas["bedroom"] = FakeAreaEntry(
            "bedroom", "Bedroom", labels={"lbl_no_night"}
        )
        hass.entity_registry.entities = {
            "binary_sensor.bed_occ": FakeEntityEntry(
                "binary_sensor.bed_occ", "binary_sensor", area_id="bedroom", device_class="occupancy"
            ),
            "light.bed_ceiling": FakeEntityEntry(
                "light.bed_ceiling", "light", area_id="bedroom", original_name="Ceiling"
            ),
            "light.bed_lamp": FakeEntityEntry(
                "light.bed_lamp", "light", area_id="bedroom", original_name="Nightstand Lamp"
            ),
            "light.bed_underbed": FakeEntityEntry(
                "light.bed_underbed",
                "light",
                area_id="bedroom",
                original_name="Underbed Strip",
                labels={"lbl_allow_night"},
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.bed_occ", "off", fire=False)
        for lid in ("light.bed_ceiling", "light.bed_lamp", "light.bed_underbed"):
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_bedroom_area",
            title="Bedroom",
            data={CONF_AREA_IDS: ["bedroom"], CONF_NAME: "Bedroom"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()

        # Both untagged bedroom lights inherit area no_night; underbed opts back in!
        self.assertEqual(
            set(ctrl.devices.no_night_lights),
            {"light.bed_ceiling", "light.bed_lamp"},
        )

        # At night: ceiling & nightstand stay OFF; only opt-in underbed strip turns ON
        await ctrl.async_set_mood(MOOD_NIGHT)
        hass.states.set("binary_sensor.bed_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.bed_lamp").state, "off")
        self.assertEqual(hass.states.get("light.bed_underbed").state, "on")

        # In day mode: all bedroom lights work normally
        await ctrl.async_set_mood(MOOD_DAY)
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.bed_lamp").state, "on")

        await ctrl.async_stop()

    async def test_only_mood_labels_for_kitchen_under_cabinet_light(self) -> None:
        """Under-cabinet light tagged `lumina_only_cook` + `lumina_only_clean` stays OFF otherwise."""
        hass = FakeHass()
        hass.label_registry.labels = {
            "lbl_cook": FakeLabelEntry("lbl_cook", "Lumina Only Cook"),
            "lbl_clean": FakeLabelEntry("lbl_clean", "Lumina Only Clean"),
        }
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Kitchen")
        hass.entity_registry.entities = {
            "binary_sensor.kitchen_occ": FakeEntityEntry(
                "binary_sensor.kitchen_occ",
                "binary_sensor",
                area_id="kitchen",
                device_class="occupancy",
            ),
            "light.kitchen_ceiling": FakeEntityEntry(
                "light.kitchen_ceiling", "light", area_id="kitchen", original_name="Ceiling"
            ),
            "light.kitchen_under_cabinet": FakeEntityEntry(
                "light.kitchen_under_cabinet",
                "light",
                area_id="kitchen",
                original_name="Under Cabinet",
                labels={"lbl_cook", "lbl_clean"},
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.kitchen_occ", "off", fire=False)
        for lid in ("light.kitchen_ceiling", "light.kitchen_under_cabinet"):
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_kitchen_uc",
            title="Kitchen",
            data={CONF_AREA_IDS: ["kitchen"], CONF_NAME: "Kitchen"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()

        self.assertEqual(
            ctrl.devices.only_moods_by_light["light.kitchen_under_cabinet"],
            ("clean", "cook"),
        )

        # 1. Enter kitchen in `auto` mood -> ceiling ON, under-cabinet stays OFF!
        hass.states.set("binary_sensor.kitchen_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.kitchen_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.kitchen_under_cabinet").state, "off")

        # 2. Switch to `cook` -> under-cabinet turns ON!
        await ctrl.async_set_mood(MOOD_COOK)
        self.assertEqual(hass.states.get("light.kitchen_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.kitchen_under_cabinet").state, "on")

        # 3. Switch to `dinner` -> under-cabinet turns OFF!
        await ctrl.async_set_mood(MOOD_DINNER)
        self.assertEqual(hass.states.get("light.kitchen_under_cabinet").state, "off")

        # 4. Switch to `clean` -> under-cabinet turns ON at bright task light!
        await ctrl.async_set_mood(MOOD_CLEAN)
        self.assertEqual(hass.states.get("light.kitchen_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.kitchen_under_cabinet").state, "on")

        # 5. Back to `auto` -> under-cabinet turns OFF again!
        await ctrl.async_set_mood(MOOD_AUTO)
        self.assertEqual(hass.states.get("light.kitchen_under_cabinet").state, "off")

        await ctrl.async_stop()

    async def test_multi_zone_mmwave_entity_area_suppresses_global_sensor(self) -> None:
        """Splitting mmWave zones across Areas automatically drops the global radar sensor."""
        hass = FakeHass()
        hass.area_registry.areas["living_room"] = FakeAreaEntry("living_room", "Living Room")
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Kitchen")
        hass.area_registry.areas["hallway"] = FakeAreaEntry("hallway", "Hallway")
        hass.device_registry.devices["dev_mmwave"] = FakeDeviceEntry(
            "dev_mmwave", "living_room"
        )
        hass.entity_registry.entities = {
            # Whole-radar global + raw target entities (all inheriting living_room)
            "binary_sensor.mmwave_occupancy": FakeEntityEntry(
                "binary_sensor.mmwave_occupancy",
                "binary_sensor",
                device_id="dev_mmwave",
                device_class="occupancy",
                original_name="Occupancy",
            ),
            "binary_sensor.mmwave_moving_target": FakeEntityEntry(
                "binary_sensor.mmwave_moving_target",
                "binary_sensor",
                device_id="dev_mmwave",
                device_class="motion",
                original_name="Moving Target",
            ),
            "binary_sensor.mmwave_still_target": FakeEntityEntry(
                "binary_sensor.mmwave_still_target",
                "binary_sensor",
                device_id="dev_mmwave",
                device_class="occupancy",
                original_name="Still Target",
            ),
            # Zone 1 left inheriting living_room; Zones 2 & 3 moved to Kitchen & Hallway
            "binary_sensor.mmwave_zone_1_occupancy": FakeEntityEntry(
                "binary_sensor.mmwave_zone_1_occupancy",
                "binary_sensor",
                device_id="dev_mmwave",
                device_class="occupancy",
                original_name="Zone 1 Occupancy",
            ),
            "binary_sensor.mmwave_zone_2_occupancy": FakeEntityEntry(
                "binary_sensor.mmwave_zone_2_occupancy",
                "binary_sensor",
                area_id="kitchen",
                device_id="dev_mmwave",
                device_class="occupancy",
                original_name="Zone 2 Occupancy",
            ),
            "binary_sensor.mmwave_zone_3_occupancy": FakeEntityEntry(
                "binary_sensor.mmwave_zone_3_occupancy",
                "binary_sensor",
                area_id="hallway",
                device_id="dev_mmwave",
                device_class="occupancy",
                original_name="Zone 3 Occupancy",
            ),
            "light.living_ceiling": FakeEntityEntry(
                "light.living_ceiling", "light", area_id="living_room", original_name="Living"
            ),
            "light.kitchen_ceiling": FakeEntityEntry(
                "light.kitchen_ceiling", "light", area_id="kitchen", original_name="Kitchen"
            ),
        }

        living = discover_areas_devices(hass, ["living_room"])
        kitchen = discover_areas_devices(hass, ["kitchen"])
        hallway = discover_areas_devices(hass, ["hallway"])

        self.assertEqual(
            living.occupancy_sensors, ("binary_sensor.mmwave_zone_1_occupancy",)
        )
        self.assertIn(
            "binary_sensor.mmwave_occupancy", living.suppressed_occupancy_sensors
        )
        self.assertIn(
            "binary_sensor.mmwave_moving_target", living.suppressed_occupancy_sensors
        )
        self.assertEqual(
            kitchen.occupancy_sensors, ("binary_sensor.mmwave_zone_2_occupancy",)
        )
        self.assertEqual(
            hallway.occupancy_sensors, ("binary_sensor.mmwave_zone_3_occupancy",)
        )

        # Verify end-to-end: walking into Kitchen fires global occupancy + Zone 2,
        # turning ON Kitchen lights while Living Room stays completely OFF!
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        for eid in (
            "binary_sensor.mmwave_occupancy",
            "binary_sensor.mmwave_zone_1_occupancy",
            "binary_sensor.mmwave_zone_2_occupancy",
            "binary_sensor.mmwave_zone_3_occupancy",
        ):
            hass.states.set(eid, "off", fire=False)
        for lid in ("light.living_ceiling", "light.kitchen_ceiling"):
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        arb = LightArbitrator()
        ctrl_living = RoomController(
            hass,
            FakeConfigEntry("e_living", "Living Room", {CONF_AREA_IDS: ["living_room"]}),
            arb,
        )
        ctrl_kitchen = RoomController(
            hass,
            FakeConfigEntry("e_kitchen", "Kitchen", {CONF_AREA_IDS: ["kitchen"]}),
            arb,
        )
        await ctrl_living.async_start()
        await ctrl_kitchen.async_start()

        # Global sensor + Zone 2 turn ON (person enters Kitchen)
        hass.states.set("binary_sensor.mmwave_occupancy", "on")
        hass.states.set("binary_sensor.mmwave_zone_2_occupancy", "on")
        await hass.flush_tasks()

        self.assertEqual(hass.states.get("light.kitchen_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.living_ceiling").state, "off")

        await ctrl_living.async_stop()
        await ctrl_kitchen.async_stop()

    async def test_multi_zone_mmwave_room_labels_and_shared_zone_and_lux(self) -> None:
        """`lumina_room_<area>` routes FP2 zones (including 1-to-many) & shares lux."""
        hass = FakeHass()
        hass.area_registry.areas["living_room"] = FakeAreaEntry("living_room", "Wohnzimmer")
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Küche")
        hass.area_registry.areas["hallway"] = FakeAreaEntry("hallway", "Flur")
        hass.label_registry.labels = {
            "lbl_w": FakeLabelEntry("lbl_w", "lumina_room_wohnzimmer"),
            "lbl_k": FakeLabelEntry("lbl_k", "lumina_room_kueche"),
            "lbl_f": FakeLabelEntry("lbl_f", "lumina_room_flur"),
        }
        hass.device_registry.devices["dev_fp2"] = FakeDeviceEntry("dev_fp2", "living_room")
        hass.entity_registry.entities = {
            # Aqara FP2 sensor 1 = whole room global sensor (inherited, unlabeled)
            "binary_sensor.fp2_presence_sensor_1": FakeEntityEntry(
                "binary_sensor.fp2_presence_sensor_1",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                original_name="Presence Sensor 1",
            ),
            # Zone 2 routed to Küche (using German umlaut folding kueche -> Küche)
            "binary_sensor.fp2_presence_sensor_2": FakeEntityEntry(
                "binary_sensor.fp2_presence_sensor_2",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                labels={"lbl_k"},
            ),
            # Zone 3 shared across BOTH Küche and Flur!
            "binary_sensor.fp2_presence_sensor_3": FakeEntityEntry(
                "binary_sensor.fp2_presence_sensor_3",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                labels={"lbl_k", "lbl_f"},
            ),
            # Zone 4 explicitly routed to Wohnzimmer
            "binary_sensor.fp2_presence_sensor_4": FakeEntityEntry(
                "binary_sensor.fp2_presence_sensor_4",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                labels={"lbl_w"},
            ),
            # Single illuminance sensor on FP2 shared with Küche (additive: stays in Wohnzimmer too!)
            "sensor.fp2_illuminance": FakeEntityEntry(
                "sensor.fp2_illuminance",
                "sensor",
                device_id="dev_fp2",
                device_class="illuminance",
                labels={"lbl_k"},
            ),
        }

        living = discover_areas_devices(hass, ["living_room"])
        kitchen = discover_areas_devices(hass, ["kitchen"])
        hallway = discover_areas_devices(hass, ["hallway"])

        self.assertEqual(
            living.occupancy_sensors, ("binary_sensor.fp2_presence_sensor_4",)
        )
        self.assertIn(
            "binary_sensor.fp2_presence_sensor_1", living.suppressed_occupancy_sensors
        )
        self.assertEqual(living.illuminance_sensors, ("sensor.fp2_illuminance",))

        self.assertEqual(
            kitchen.occupancy_sensors,
            (
                "binary_sensor.fp2_presence_sensor_2",
                "binary_sensor.fp2_presence_sensor_3",
            ),
        )
        self.assertEqual(kitchen.illuminance_sensors, ("sensor.fp2_illuminance",))

        self.assertEqual(
            hallway.occupancy_sensors, ("binary_sensor.fp2_presence_sensor_3",)
        )

    async def test_mmwave_ignore_zone_suppresses_global_and_raw_targets(self) -> None:
        """Tagging one zone `lumina_ignore` also suppresses the whole-radar global sensor."""
        hass = FakeHass()
        hass.area_registry.areas["ankleide"] = FakeAreaEntry("ankleide", "Ankleide")
        hass.label_registry.labels = {
            "lbl_ign": FakeLabelEntry("lbl_ign", "Lumina Ignore"),
        }
        hass.device_registry.devices["dev_radar"] = FakeDeviceEntry(
            "dev_radar", "ankleide"
        )
        hass.entity_registry.entities = {
            "binary_sensor.radar_occupancy": FakeEntityEntry(
                "binary_sensor.radar_occupancy",
                "binary_sensor",
                device_id="dev_radar",
                device_class="occupancy",
            ),
            "binary_sensor.radar_moving_target": FakeEntityEntry(
                "binary_sensor.radar_moving_target",
                "binary_sensor",
                device_id="dev_radar",
                device_class="motion",
            ),
            "binary_sensor.radar_zone_1": FakeEntityEntry(
                "binary_sensor.radar_zone_1",
                "binary_sensor",
                device_id="dev_radar",
                device_class="occupancy",
            ),
            "binary_sensor.radar_zone_2": FakeEntityEntry(
                "binary_sensor.radar_zone_2",
                "binary_sensor",
                device_id="dev_radar",
                device_class="occupancy",
                labels={"lbl_ign"},
            ),
        }

        ankleide = discover_areas_devices(hass, ["ankleide"])
        self.assertEqual(ankleide.occupancy_sensors, ("binary_sensor.radar_zone_1",))
        self.assertIn(
            "binary_sensor.radar_occupancy", ankleide.suppressed_occupancy_sensors
        )

    async def test_aqara_fp2_zero_click_named_zones_across_rooms(self) -> None:
        """FP2 zones named after HA Areas (`Küche`, `Esszimmer`, `Wohnzimmer`) auto-route!"""
        hass = FakeHass()
        hass.area_registry.areas["kuche"] = FakeAreaEntry("kuche", "Küche")
        hass.area_registry.areas["esszimmer"] = FakeAreaEntry("esszimmer", "Esszimmer")
        hass.area_registry.areas["wohnzimmer"] = FakeAreaEntry("wohnzimmer", "Wohnzimmer")
        hass.device_registry.devices["dev_fp2"] = FakeDeviceEntry("dev_fp2", "kuche")
        hass.entity_registry.entities = {
            "binary_sensor.fp2_presence_1": FakeEntityEntry(
                "binary_sensor.fp2_presence_1",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                name="complete",
                original_name="Presence Sensor 1",
            ),
            "binary_sensor.fp2_presence_2": FakeEntityEntry(
                "binary_sensor.fp2_presence_2",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                name="Esszimmer",
                original_name="Presence Sensor 2",
            ),
            "binary_sensor.fp2_presence_3": FakeEntityEntry(
                "binary_sensor.fp2_presence_3",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                name="Küche",
                original_name="Presence Sensor 3",
            ),
            "binary_sensor.fp2_presence_4": FakeEntityEntry(
                "binary_sensor.fp2_presence_4",
                "binary_sensor",
                device_id="dev_fp2",
                device_class="occupancy",
                name="Wohnzimmer",
                original_name="Presence Sensor 4",
            ),
            "sensor.fp2_light_sensor": FakeEntityEntry(
                "sensor.fp2_light_sensor",
                "sensor",
                device_id="dev_fp2",
                device_class="illuminance",
                original_name="Light Sensor",
            ),
            # Wohnzimmer has its own local lux sensor; Esszimmer does not
            "sensor.wohnzimmer_lux": FakeEntityEntry(
                "sensor.wohnzimmer_lux",
                "sensor",
                area_id="wohnzimmer",
                device_class="illuminance",
            ),
        }

        kuche = discover_areas_devices(hass, ["kuche"])
        esszimmer = discover_areas_devices(hass, ["esszimmer"])
        wohnzimmer = discover_areas_devices(hass, ["wohnzimmer"])
        open_plan = discover_areas_devices(hass, ["kuche", "esszimmer"])

        # Küche gets ONLY Küche zone (complete suppressed, Esszimmer & Wohnzimmer excluded)
        self.assertEqual(kuche.occupancy_sensors, ("binary_sensor.fp2_presence_3",))
        self.assertIn("binary_sensor.fp2_presence_1", kuche.suppressed_occupancy_sensors)
        self.assertEqual(kuche.illuminance_sensors, ("sensor.fp2_light_sensor",))

        # Esszimmer gets ONLY Esszimmer zone + automatically borrows FP2 lux sensor!
        self.assertEqual(esszimmer.occupancy_sensors, ("binary_sensor.fp2_presence_2",))
        self.assertEqual(esszimmer.illuminance_sensors, ("sensor.fp2_light_sensor",))

        # Wohnzimmer gets ONLY Wohnzimmer zone + keeps its own local lux sensor!
        self.assertEqual(wohnzimmer.occupancy_sensors, ("binary_sensor.fp2_presence_4",))
        self.assertEqual(wohnzimmer.illuminance_sensors, ("sensor.wohnzimmer_lux",))

        # Open-plan Küche & Esszimmer gets BOTH Küche + Esszimmer, ignores complete & Wohnzimmer!
        self.assertEqual(
            open_plan.occupancy_sensors,
            ("binary_sensor.fp2_presence_2", "binary_sensor.fp2_presence_3"),
        )
        self.assertIn(
            "binary_sensor.fp2_presence_1", open_plan.suppressed_occupancy_sensors
        )

    async def test_central_hub_night_mode_and_emergency_mode(self) -> None:
        """Central Hub coordinates whole-apartment Night Mode and 100% Emergency Mode."""
        hass = FakeHass()
        hass.label_registry.labels = {
            "lbl_no_night": FakeLabelEntry("lbl_no_night", "lumina_no_night"),
            "lbl_only_cook": FakeLabelEntry("lbl_only_cook", "lumina_only_cook"),
        }
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Kitchen")
        hass.area_registry.areas["living"] = FakeAreaEntry("living", "Living Room")
        hass.area_registry.areas["bedroom"] = FakeAreaEntry(
            "bedroom", "Bedroom", labels={"lbl_no_night"}
        )
        hass.entity_registry.entities = {
            "binary_sensor.kitchen_occ": FakeEntityEntry(
                "binary_sensor.kitchen_occ",
                "binary_sensor",
                area_id="kitchen",
                device_class="occupancy",
            ),
            "binary_sensor.living_occ": FakeEntityEntry(
                "binary_sensor.living_occ",
                "binary_sensor",
                area_id="living",
                device_class="occupancy",
            ),
            "binary_sensor.bedroom_occ": FakeEntityEntry(
                "binary_sensor.bedroom_occ",
                "binary_sensor",
                area_id="bedroom",
                device_class="occupancy",
            ),
            "light.kitchen_ceiling": FakeEntityEntry(
                "light.kitchen_ceiling", "light", area_id="kitchen", original_name="Ceiling"
            ),
            "light.kitchen_under_cabinet": FakeEntityEntry(
                "light.kitchen_under_cabinet",
                "light",
                area_id="kitchen",
                original_name="Under Cabinet",
                labels={"lbl_only_cook"},
            ),
            "light.living_lamp": FakeEntityEntry(
                "light.living_lamp", "light", area_id="living", original_name="Floor Lamp"
            ),
            "light.bedroom_ceiling": FakeEntityEntry(
                "light.bedroom_ceiling", "light", area_id="bedroom", original_name="Ceiling"
            ),
        }

        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.kitchen_occ", "off", fire=False)
        hass.states.set("binary_sensor.living_occ", "on", fire=False)
        hass.states.set("binary_sensor.bedroom_occ", "off", fire=False)
        for lid in (
            "light.kitchen_ceiling",
            "light.kitchen_under_cabinet",
            "light.living_lamp",
            "light.bedroom_ceiling",
            "light.corridor_extra",
        ):
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        arb = LightArbitrator()
        ctrl_kitchen = RoomController(
            hass, FakeConfigEntry("e_k", "Kitchen", {CONF_AREA_IDS: ["kitchen"]}), arb
        )
        ctrl_living = RoomController(
            hass, FakeConfigEntry("e_l", "Living Room", {CONF_AREA_IDS: ["living"]}), arb
        )
        ctrl_bed = RoomController(
            hass, FakeConfigEntry("e_b", "Bedroom", {CONF_AREA_IDS: ["bedroom"]}), arb
        )
        hub = HubController(
            hass,
            FakeConfigEntry(
                "e_hub",
                "Lumina Home",
                {CONF_ENTRY_TYPE: ENTRY_TYPE_HUB, CONF_NAME: "Lumina Home"},
                options={CONF_EXTRA_EMERGENCY_LIGHTS: ["light.corridor_extra"]},
            ),
            arb,
        )

        await ctrl_kitchen.async_start()
        await ctrl_living.async_start()
        await ctrl_bed.async_start()
        await hub.async_start()
        hub.attach_room(ctrl_kitchen)
        hub.attach_room(ctrl_living)
        hub.attach_room(ctrl_bed)

        # Living Room is occupied and set to Relax; Kitchen & Bedroom are unoccupied in Auto
        await ctrl_living.async_set_mood(MOOD_RELAX)
        await ctrl_living.async_manual_turn_on()
        self.assertEqual(hub.home_status, HUB_STATUS_NORMAL)
        self.assertTrue(hub.any_room_occupied)

        # 1. Turn ON Whole-Home Night Mode -> all rooms switch to `night`
        await hub.async_set_night_mode(True)
        self.assertTrue(hub.night_mode)
        self.assertEqual(hub.home_status, HUB_STATUS_NIGHT)
        self.assertEqual(ctrl_kitchen.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_living.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_bed.mood, MOOD_NIGHT)

        # Bedroom stays OFF even on motion because Bedroom Area is tagged `lumina_no_night`
        hass.states.set("binary_sensor.bedroom_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.bedroom_ceiling").state, "off")

        # 2. Activate EMERGENCY MODE -> EVERY light EVERYWHERE blasts to 100% / 5000K!
        #    (even unoccupied Kitchen, `lumina_only_cook`, `lumina_no_night` Bedroom, AND extra corridor light!)
        await hub.async_set_emergency_mode(True)
        self.assertTrue(hub.emergency_mode)
        self.assertEqual(hub.home_status, HUB_STATUS_EMERGENCY)
        for ctrl in (ctrl_kitchen, ctrl_living, ctrl_bed):
            self.assertEqual(ctrl.room_state, STATE_EMERGENCY)
        for lid in (
            "light.kitchen_ceiling",
            "light.kitchen_under_cabinet",
            "light.living_lamp",
            "light.bedroom_ceiling",
            "light.corridor_extra",
        ):
            st = hass.states.get(lid)
            self.assertEqual(st.state, "on", f"{lid} must be ON in emergency mode")
            self.assertEqual(st.attributes.get("brightness"), 255)
            self.assertEqual(st.attributes.get("color_temp_kelvin"), 5000)

        # 3. Deactivate EMERGENCY MODE -> cleanly restores!
        #    - Unoccupied Kitchen & extra corridor light turn OFF
        #    - Occupied Bedroom (in night mode + `lumina_no_night`) turns OFF
        #    - Occupied Living Room resumes Night Mode cleanly!
        await hub.async_set_emergency_mode(False)
        self.assertFalse(hub.emergency_mode)
        self.assertEqual(hub.home_status, HUB_STATUS_NIGHT)
        self.assertEqual(ctrl_kitchen.room_state, STATE_OFF)
        self.assertEqual(hass.states.get("light.kitchen_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.kitchen_under_cabinet").state, "off")
        self.assertEqual(hass.states.get("light.corridor_extra").state, "off")
        self.assertEqual(hass.states.get("light.bedroom_ceiling").state, "off")
        self.assertEqual(ctrl_living.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.living_lamp").state, "on")

        # 4. Turn OFF Night Mode -> restores each room's pre-night mood (Living=relax, others=auto)!
        await hub.async_set_night_mode(False)
        self.assertFalse(hub.night_mode)
        self.assertEqual(hub.home_status, HUB_STATUS_NORMAL)
        self.assertEqual(ctrl_living.mood, MOOD_RELAX)
        self.assertEqual(ctrl_kitchen.mood, MOOD_AUTO)
        self.assertEqual(ctrl_bed.mood, MOOD_AUTO)

        # 5. Master All Automation toggle
        await hub.async_set_all_automation(False)
        self.assertEqual(hub.home_status, HUB_STATUS_PAUSED)
        await hub.async_set_all_automation(True)
        self.assertEqual(hub.home_status, HUB_STATUS_NORMAL)

        await hub.async_stop()
        await ctrl_kitchen.async_stop()
        await ctrl_living.async_stop()
        await ctrl_bed.async_stop()

    async def test_tv_off_lights_label_and_option_suppress_glare_while_tv_on(self) -> None:
        """`lumina_no_tv` & `CONF_TV_OFF_LIGHTS` keep glare lights OFF whenever TV is on."""
        hass = FakeHass()
        hass.area_registry.areas["living"] = FakeAreaEntry("living", "Living Room")
        hass.label_registry.labels["lumina_no_tv"] = FakeLabelEntry(
            "lumina_no_tv", "Lumina No TV"
        )
        hass.entity_registry.entities = {
            "binary_sensor.living_occ": FakeEntityEntry(
                "binary_sensor.living_occ",
                "binary_sensor",
                area_id="living",
                device_class="occupancy",
            ),
            "light.living_ceiling": FakeEntityEntry(
                "light.living_ceiling",
                "light",
                area_id="living",
                original_name="Ceiling",
                labels={"lumina_no_tv"},
            ),
            "light.living_table_lamp": FakeEntityEntry(
                "light.living_table_lamp",
                "light",
                area_id="living",
                original_name="Table Lamp",
            ),
            "light.living_sofa_strip": FakeEntityEntry(
                "light.living_sofa_strip",
                "light",
                area_id="living",
                original_name="Sofa Strip",
            ),
            "media_player.living_tv": FakeEntityEntry(
                "media_player.living_tv",
                "media_player",
                area_id="living",
                original_name="Living TV",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -10.0}, fire=False)
        hass.states.set("binary_sensor.living_occ", "on", fire=False)
        for lid in (
            "light.living_ceiling",
            "light.living_table_lamp",
            "light.living_sofa_strip",
        ):
            hass.states.set(
                lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False
            )
        hass.states.set("media_player.living_tv", "off", fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_living_tv",
            title="Living Room",
            data={CONF_AREA_ID: "living", CONF_NAME: "Living Room"},
            options={CONF_TV_OFF_LIGHTS: ["light.living_table_lamp"]},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()
        # Disable Auto Movie to prove TV glare suppression works independently
        await ctrl.async_set_auto_movie_enabled(False)
        await ctrl.async_set_mood(MOOD_RELAX)
        await ctrl.async_manual_turn_on()
        self.assertEqual(hass.states.get("light.living_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.living_table_lamp").state, "on")
        self.assertEqual(hass.states.get("light.living_sofa_strip").state, "on")

        # Turn TV on -> labeled + configured lights turn OFF immediately, no manual override
        hass.states.set("media_player.living_tv", "on")
        await hass.flush_tasks()
        self.assertTrue(ctrl.is_tv_on)
        self.assertFalse(ctrl.is_manual_override)
        self.assertEqual(ctrl.mood, MOOD_RELAX)
        self.assertEqual(hass.states.get("light.living_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.living_table_lamp").state, "off")
        self.assertEqual(hass.states.get("light.living_sofa_strip").state, "on")

        # Remains OFF across paused & idle states
        for tv_state in ("paused", "idle"):
            hass.states.set("media_player.living_tv", tv_state)
            await hass.flush_tasks()
            self.assertTrue(ctrl.is_tv_on)
            self.assertEqual(hass.states.get("light.living_ceiling").state, "off")
            self.assertEqual(hass.states.get("light.living_table_lamp").state, "off")
            self.assertEqual(hass.states.get("light.living_sofa_strip").state, "on")

        # Emergency Mode overrides TV suppression; clearing Emergency restores it
        await ctrl.async_set_emergency(True)
        self.assertEqual(hass.states.get("light.living_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.living_table_lamp").state, "on")
        await ctrl.async_set_emergency(False)
        self.assertEqual(hass.states.get("light.living_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.living_table_lamp").state, "off")
        self.assertEqual(hass.states.get("light.living_sofa_strip").state, "on")

        # TV turns off -> glare lights smoothly return ON
        hass.states.set("media_player.living_tv", "off")
        await hass.flush_tasks()
        self.assertFalse(ctrl.is_tv_on)
        self.assertEqual(hass.states.get("light.living_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.living_table_lamp").state, "on")

        # Entering room while TV is already on keeps glare lights OFF from the start
        hass.states.set("binary_sensor.living_occ", "off")
        await hass.flush_tasks()
        await ctrl.async_manual_turn_off()
        hass.states.set("media_player.living_tv", "on")
        await hass.flush_tasks()
        hass.states.set("binary_sensor.living_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.living_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.living_table_lamp").state, "off")
        self.assertEqual(hass.states.get("light.living_sofa_strip").state, "on")

        await ctrl.async_stop()

    async def test_auto_movie_handles_init7_tv_app_and_tv_on_state(self) -> None:
        """Auto Movie stays active on Init7 (`TV7`) idle app & TV `on`, restores on Spotify/Home."""
        hass = FakeHass()
        hass.area_registry.areas["tv_room"] = FakeAreaEntry("tv_room", "TV Room")
        hass.entity_registry.entities = {
            "binary_sensor.tv_room_occ": FakeEntityEntry(
                "binary_sensor.tv_room_occ",
                "binary_sensor",
                area_id="tv_room",
                device_class="occupancy",
            ),
            "light.tv_room_ceiling": FakeEntityEntry(
                "light.tv_room_ceiling",
                "light",
                area_id="tv_room",
                original_name="Ceiling",
            ),
            "light.tv_room_lamp": FakeEntityEntry(
                "light.tv_room_lamp",
                "light",
                area_id="tv_room",
                original_name="Floor Lamp",
            ),
            "media_player.apple_tv": FakeEntityEntry(
                "media_player.apple_tv",
                "media_player",
                area_id="tv_room",
                original_name="Apple TV",
            ),
            "media_player.smart_tv": FakeEntityEntry(
                "media_player.smart_tv",
                "media_player",
                area_id="tv_room",
                original_name="Samsung TV",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -10.0}, fire=False)
        hass.states.set("binary_sensor.tv_room_occ", "on", fire=False)
        hass.states.set(
            "light.tv_room_ceiling",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )
        hass.states.set(
            "light.tv_room_lamp",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )
        hass.states.set("media_player.apple_tv", "idle", fire=False)
        hass.states.set("media_player.smart_tv", "off", {"device_class": "tv"}, fire=False)

        entry = FakeConfigEntry(
            entry_id="entry_tv_room",
            title="TV Room",
            data={CONF_AREA_ID: "tv_room", CONF_NAME: "TV Room"},
        )
        ctrl = RoomController(hass, entry, LightArbitrator())
        await ctrl.async_start()
        await ctrl.async_manual_turn_on()
        self.assertEqual(ctrl.mood, MOOD_AUTO)

        # YouTube playing enters movie mood
        hass.states.set(
            "media_player.apple_tv",
            "playing",
            {"media_content_type": "video", "app_name": "YouTube"},
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_MOVIE)

        # Switching to Init7 (`TV7` reporting `idle` with app_name/app_id) keeps movie mood!
        hass.states.set(
            "media_player.apple_tv",
            "idle",
            {"app_name": "TV7", "app_id": "ch.init7.tv7"},
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_MOVIE)
        self.assertEqual(hass.states.get("light.tv_room_ceiling").state, "off")

        # Switching to Spotify restores previous mood
        hass.states.set(
            "media_player.apple_tv",
            "playing",
            {"app_name": "Spotify", "app_id": "com.spotify.client"},
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_AUTO)

        # Smart TV reporting plain `on` after dusk activates movie mood
        hass.states.set("media_player.apple_tv", "idle", {})
        hass.states.set("media_player.smart_tv", "on", {"device_class": "tv"})
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_MOVIE)

        # Smart TV turns off + Apple TV idle on Home Screen -> restores `auto`
        hass.states.set("media_player.smart_tv", "off", {"device_class": "tv"})
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_AUTO)

        await ctrl.async_stop()

    def test_tv_discovery_german_keywords_and_lumina_tv_label(self) -> None:
        """German TV keywords and `lumina_tv` labels discover cleanly without occ bleed."""
        hass = FakeHass()
        hass.area_registry.areas["wohnzimmer"] = FakeAreaEntry(
            "wohnzimmer", "Wohnzimmer"
        )
        hass.label_registry.labels["lumina_tv"] = FakeLabelEntry(
            "lumina_tv", "Lumina TV"
        )
        hass.entity_registry.entities = {
            "media_player.wohnzimmer_fernseher": FakeEntityEntry(
                "media_player.wohnzimmer_fernseher",
                "media_player",
                area_id="wohnzimmer",
                original_name="Wohnzimmer Fernseher",
            ),
            "remote.wohnzimmer_tv": FakeEntityEntry(
                "remote.wohnzimmer_tv",
                "remote",
                area_id="wohnzimmer",
                original_name="Apple TV Remote",
                labels={"lumina_tv"},
            ),
            "binary_sensor.tv_power": FakeEntityEntry(
                "binary_sensor.tv_power",
                "binary_sensor",
                area_id="wohnzimmer",
                device_class="occupancy",
                original_name="TV Power",
                labels={"lumina_tv"},
            ),
            "binary_sensor.wz_occ": FakeEntityEntry(
                "binary_sensor.wz_occ",
                "binary_sensor",
                area_id="wohnzimmer",
                device_class="occupancy",
                original_name="WZ Motion",
            ),
        }
        devices = discover_area_devices(hass, "wohnzimmer")
        self.assertEqual(
            devices.media_players,
            (
                "binary_sensor.tv_power",
                "media_player.wohnzimmer_fernseher",
                "remote.wohnzimmer_tv",
            ),
        )
        self.assertEqual(devices.occupancy_sensors, ("binary_sensor.wz_occ",))

    async def test_auto_movie_never_overrides_night_mode(self) -> None:
        """Auto Movie must never pull a room out of `night` mood or revert it later."""
        hass = FakeHass()
        hass.area_registry.areas["bedroom"] = FakeAreaEntry("bedroom", "Bedroom")
        hass.label_registry.labels["lumina_no_night"] = FakeLabelEntry(
            "lumina_no_night", "Lumina No Night"
        )
        hass.entity_registry.entities = {
            "binary_sensor.bed_occ": FakeEntityEntry(
                "binary_sensor.bed_occ",
                "binary_sensor",
                area_id="bedroom",
                device_class="occupancy",
            ),
            "light.bed_lamp": FakeEntityEntry(
                "light.bed_lamp",
                "light",
                area_id="bedroom",
                original_name="Nightstand Lamp",
                labels={"lumina_no_night"},
            ),
            "media_player.bed_tv": FakeEntityEntry(
                "media_player.bed_tv",
                "media_player",
                area_id="bedroom",
                original_name="Bedroom Apple TV",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.bed_occ", "on", fire=False)
        hass.states.set(
            "light.bed_lamp",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )
        hass.states.set("media_player.bed_tv", "idle", fire=False)

        ctrl = RoomController(
            hass,
            FakeConfigEntry("e_bed_tv", "Bedroom", {CONF_AREA_ID: "bedroom"}),
            LightArbitrator(),
        )
        await ctrl.async_start()

        # 1. TV playing while in NIGHT mood must NOT switch to movie or turn lamp on
        await ctrl.async_set_mood(MOOD_NIGHT)
        hass.states.set(
            "media_player.bed_tv",
            "idle",
            {"app_name": "TV7", "app_id": "ch.init7.tv7"},
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_lamp").state, "off")

        hass.states.set(
            "media_player.bed_tv",
            "playing",
            {"media_content_type": "video", "app_name": "YouTube"},
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_lamp").state, "off")

        # 2. Switch to AUTO while TV is playing -> Auto Movie kicks in (`movie`).
        #    Then enter NIGHT -> turning TV off or disabling auto_movie must keep NIGHT!
        hass.states.set("media_player.bed_tv", "idle", {})
        await hass.flush_tasks()
        await ctrl.async_set_mood(MOOD_AUTO)
        hass.states.set(
            "media_player.bed_tv",
            "playing",
            {"media_content_type": "video", "app_name": "YouTube"},
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_MOVIE)

        await ctrl.async_set_mood(MOOD_NIGHT)
        self.assertEqual(ctrl.mood, MOOD_NIGHT)
        hass.states.set("media_player.bed_tv", "off", {})
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_lamp").state, "off")

        # 3. Disabling auto_movie while in NIGHT leaves NIGHT completely untouched
        await ctrl.async_set_auto_movie_enabled(False)
        self.assertEqual(ctrl.mood, MOOD_NIGHT)

        await ctrl.async_stop()

    async def test_boot_restore_race_does_not_turn_on_lights_before_night_restored(
        self,
    ) -> None:
        """Deferred listener activation prevents waking a sleeping bedroom on HA reboot."""
        hass = FakeHass()
        hass.label_registry.labels["lumina_no_night"] = FakeLabelEntry(
            "lumina_no_night", "Lumina No Night"
        )
        hass.area_registry.areas["bedroom"] = FakeAreaEntry(
            "bedroom", "Bedroom", labels={"lumina_no_night"}
        )
        hass.entity_registry.entities = {
            "binary_sensor.bed_occ": FakeEntityEntry(
                "binary_sensor.bed_occ",
                "binary_sensor",
                area_id="bedroom",
                device_class="occupancy",
            ),
            "light.bed_ceiling": FakeEntityEntry(
                "light.bed_ceiling",
                "light",
                area_id="bedroom",
                original_name="Ceiling",
            ),
        }
        hass.states.set("sun.sun", "above_horizon", {"elevation": 25.0}, fire=False)
        hass.states.set("binary_sensor.bed_occ", "unknown", fire=False)
        hass.states.set(
            "light.bed_ceiling",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )

        ctrl = RoomController(
            hass,
            FakeConfigEntry("e_bed_boot", "Bedroom", {CONF_AREA_ID: "bedroom"}),
            LightArbitrator(),
        )
        await ctrl.async_start(attach_listeners=False)

        # Occupancy flips unknown -> on BEFORE RestoreEntity loads MOOD_NIGHT
        hass.states.set("binary_sensor.bed_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "off")

        # Now RestoreEntity restores MOOD_NIGHT, then listeners activate
        ctrl.restore_mood(MOOD_NIGHT)
        ctrl.async_activate_listeners()

        # Further motion pulses while sleeping stay 100% dark
        hass.states.set("binary_sensor.bed_occ", "off")
        await hass.flush_tasks()
        hass.states.set("binary_sensor.bed_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.mood, MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "off")

        await ctrl.async_stop()

    async def test_leaving_night_mode_to_auto_respects_bright_daylight(self) -> None:
        """Switching occupied bedroom `night -> auto` suppresses lights when bright."""
        hass = FakeHass()
        hass.label_registry.labels["lumina_no_night"] = FakeLabelEntry(
            "lumina_no_night", "Lumina No Night"
        )
        hass.area_registry.areas["bedroom"] = FakeAreaEntry(
            "bedroom", "Bedroom", labels={"lumina_no_night"}
        )
        hass.entity_registry.entities = {
            "binary_sensor.bed_occ": FakeEntityEntry(
                "binary_sensor.bed_occ",
                "binary_sensor",
                area_id="bedroom",
                device_class="occupancy",
            ),
            "sensor.bed_lux": FakeEntityEntry(
                "sensor.bed_lux",
                "sensor",
                area_id="bedroom",
                device_class="illuminance",
            ),
            "light.bed_ceiling": FakeEntityEntry(
                "light.bed_ceiling",
                "light",
                area_id="bedroom",
                original_name="Ceiling",
            ),
        }
        hass.states.set("sun.sun", "above_horizon", {"elevation": 35.0}, fire=False)
        hass.states.set("binary_sensor.bed_occ", "on", fire=False)
        hass.states.set("sensor.bed_lux", "500", fire=False)
        hass.states.set(
            "light.bed_ceiling",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )

        ctrl = RoomController(
            hass,
            FakeConfigEntry("e_bed_day", "Bedroom", {CONF_AREA_ID: "bedroom"}),
            LightArbitrator(),
        )
        await ctrl.async_start()
        await ctrl.async_set_mood(MOOD_NIGHT)
        await ctrl.async_manual_turn_on()
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "off")

        # Bright morning: switching night -> auto must transition to suppressed_daylight!
        await ctrl.async_set_mood(MOOD_AUTO)
        self.assertEqual(ctrl.room_state, STATE_SUPPRESSED_DAYLIGHT)
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "off")

        # Dark morning: switching night -> auto turns lights ON cleanly
        hass.states.set("sun.sun", "below_horizon", {"elevation": -10.0}, fire=False)
        hass.states.set("sensor.bed_lux", "5", fire=False)
        ctrl._evaluate_daylight(force_immediate=True)
        await ctrl.async_set_mood(MOOD_NIGHT)
        await ctrl.async_set_mood(MOOD_AUTO)
        self.assertEqual(ctrl.room_state, STATE_ON)
        self.assertEqual(hass.states.get("light.bed_ceiling").state, "on")

        await ctrl.async_stop()

    async def test_night_lock_switch_and_area_label_protect_bedroom_from_hub(
        self,
    ) -> None:
        """Night Lock switch & `lumina_night_lock` label keep Bedroom in `night` on Hub exit."""
        hass = FakeHass()
        hass.label_registry.labels = {
            "lbl_no_night": FakeLabelEntry("lbl_no_night", "lumina_no_night"),
            "lbl_night_lock": FakeLabelEntry("lbl_night_lock", "lumina_night_lock"),
        }
        hass.area_registry.areas["living"] = FakeAreaEntry("living", "Living Room")
        hass.area_registry.areas["bed_label"] = FakeAreaEntry(
            "bed_label", "Master Bedroom", labels={"lbl_no_night", "lbl_night_lock"}
        )
        hass.area_registry.areas["bed_switch"] = FakeAreaEntry(
            "bed_switch", "Guest Bedroom", labels={"lbl_no_night"}
        )
        hass.entity_registry.entities = {
            "binary_sensor.living_occ": FakeEntityEntry(
                "binary_sensor.living_occ",
                "binary_sensor",
                area_id="living",
                device_class="occupancy",
            ),
            "binary_sensor.bed_label_occ": FakeEntityEntry(
                "binary_sensor.bed_label_occ",
                "binary_sensor",
                area_id="bed_label",
                device_class="occupancy",
            ),
            "binary_sensor.bed_switch_occ": FakeEntityEntry(
                "binary_sensor.bed_switch_occ",
                "binary_sensor",
                area_id="bed_switch",
                device_class="occupancy",
            ),
            "light.living_lamp": FakeEntityEntry(
                "light.living_lamp", "light", area_id="living", original_name="Lamp"
            ),
            "light.bed_label_ceiling": FakeEntityEntry(
                "light.bed_label_ceiling",
                "light",
                area_id="bed_label",
                original_name="Ceiling",
            ),
            "light.bed_switch_ceiling": FakeEntityEntry(
                "light.bed_switch_ceiling",
                "light",
                area_id="bed_switch",
                original_name="Ceiling",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        for occ in (
            "binary_sensor.living_occ",
            "binary_sensor.bed_label_occ",
            "binary_sensor.bed_switch_occ",
        ):
            hass.states.set(occ, "on", fire=False)
        for lid in (
            "light.living_lamp",
            "light.bed_label_ceiling",
            "light.bed_switch_ceiling",
        ):
            hass.states.set(
                lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False
            )

        arb = LightArbitrator()
        ctrl_living = RoomController(
            hass, FakeConfigEntry("e_liv", "Living Room", {CONF_AREA_ID: "living"}), arb
        )
        ctrl_bed_label = RoomController(
            hass,
            FakeConfigEntry("e_bl", "Master Bedroom", {CONF_AREA_ID: "bed_label"}),
            arb,
        )
        ctrl_bed_switch = RoomController(
            hass,
            FakeConfigEntry("e_bs", "Guest Bedroom", {CONF_AREA_ID: "bed_switch"}),
            arb,
        )
        hub = HubController(
            hass,
            FakeConfigEntry(
                "e_hub",
                "Lumina Home",
                {CONF_ENTRY_TYPE: ENTRY_TYPE_HUB, CONF_NAME: "Lumina Home"},
            ),
            arb,
        )
        await ctrl_living.async_start()
        await ctrl_bed_label.async_start()
        await ctrl_bed_switch.async_start()
        await hub.async_start()
        hub.attach_room(ctrl_living)
        hub.attach_room(ctrl_bed_label)
        hub.attach_room(ctrl_bed_switch)

        # Enable Night Lock via switch on Guest Bedroom; Master Bedroom uses Area label
        self.assertTrue(ctrl_bed_label.devices.area_night_lock)
        self.assertTrue(ctrl_bed_label.night_lock_enabled)
        self.assertFalse(ctrl_bed_switch.night_lock_enabled)
        await ctrl_bed_switch.async_set_night_lock_enabled(True)
        self.assertTrue(ctrl_bed_switch.night_lock_enabled)

        # 1. Hub Night Mode ON puts ALL rooms into `night`
        await hub.async_set_night_mode(True)
        self.assertEqual(ctrl_living.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_bed_label.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_bed_switch.mood, MOOD_NIGHT)
        self.assertTrue(ctrl_bed_label.is_night_locked)
        self.assertTrue(ctrl_bed_switch.is_night_locked)

        # 2. Hub Night Mode OFF wakes Living Room ONLY; both bedrooms stay in `night`!
        await hub.async_set_night_mode(False)
        self.assertEqual(ctrl_living.mood, MOOD_AUTO)
        self.assertEqual(ctrl_bed_label.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_bed_switch.mood, MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_label_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.bed_switch_ceiling").state, "off")

        # 3. Hub Home Mood (`day`) and Hub All Lights ON still skip both locked bedrooms!
        await hub.async_set_home_mood(MOOD_DAY)
        self.assertEqual(ctrl_living.mood, MOOD_DAY)
        self.assertEqual(ctrl_bed_label.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_bed_switch.mood, MOOD_NIGHT)

        await hub.async_set_all_lights(True)
        self.assertEqual(hass.states.get("light.living_lamp").state, "on")
        self.assertEqual(hass.states.get("light.bed_label_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.bed_switch_ceiling").state, "off")

        # 4. Hub Emergency Mode STILL blasts 100% everywhere and restores bedrooms to dark `night`
        await hub.async_set_emergency_mode(True)
        self.assertEqual(hass.states.get("light.bed_label_ceiling").state, "on")
        self.assertEqual(hass.states.get("light.bed_switch_ceiling").state, "on")
        await hub.async_set_emergency_mode(False)
        self.assertEqual(ctrl_bed_label.mood, MOOD_NIGHT)
        self.assertEqual(ctrl_bed_switch.mood, MOOD_NIGHT)
        self.assertEqual(hass.states.get("light.bed_label_ceiling").state, "off")
        self.assertEqual(hass.states.get("light.bed_switch_ceiling").state, "off")

        # 5. Direct bedroom mood change (e.g. bedside Zigbee button) wakes bedroom cleanly!
        await ctrl_bed_label.async_set_mood(MOOD_AUTO)
        await ctrl_bed_switch.async_set_mood(MOOD_AUTO)
        self.assertEqual(ctrl_bed_label.mood, MOOD_AUTO)
        self.assertEqual(ctrl_bed_switch.mood, MOOD_AUTO)
        self.assertFalse(ctrl_bed_label.is_night_locked)
        self.assertFalse(ctrl_bed_switch.is_night_locked)

        await hub.async_stop()
        await ctrl_living.async_stop()
        await ctrl_bed_label.async_stop()
        await ctrl_bed_switch.async_stop()

    async def test_cooldown_delayed_zigbee_echo_and_orphaned_timers_never_relight_room(
        self,
    ) -> None:
        """Delayed dimming echoes & orphaned hold timers must never loop cooldown/override."""
        hass = FakeHass()
        hass.area_registry.areas["living"] = FakeAreaEntry("living", "Wohnzimmer")
        hass.entity_registry.entities = {
            "binary_sensor.living_occ": FakeEntityEntry(
                "binary_sensor.living_occ",
                "binary_sensor",
                area_id="living",
                device_class="occupancy",
            ),
            "light.mountain_view": FakeEntityEntry(
                "light.mountain_view",
                "light",
                area_id="living",
                original_name="Mountain View Strip",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -15.0}, fire=False)
        hass.states.set("binary_sensor.living_occ", "on", fire=False)
        hass.states.set(
            "light.mountain_view",
            "off",
            {"supported_color_modes": ["color_temp"]},
            fire=False,
        )

        arb = LightArbitrator()
        ctrl = RoomController(
            hass,
            FakeConfigEntry("e_living_loop", "Wohnzimmer", {CONF_AREA_ID: "living"}),
            arb,
        )
        await ctrl.async_start()
        await hass.flush_tasks()

        # 1. Room turns ON when occupied, then vacates -> hold expires -> enters COOLDOWN
        hass.states.set("binary_sensor.living_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)

        hass.states.set("binary_sensor.living_occ", "off")
        await hass.flush_tasks()
        hold_cb = [fn for secs, fn in hass.pending_timers if secs == ctrl.occupancy_hold_seconds]
        self.assertEqual(len(hold_cb), 1)
        hold_cb[0](datetime.now(UTC))
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_COOLDOWN)
        self.assertIsNotNone(ctrl._cooldown_timer)

        # 2. Age arbitrator grace window completely, then emit a delayed Zigbee brightness-only
        #    update (user_id=None) during unoccupied COOLDOWN -> must NOT enter manual_override!
        arb._recent_contexts.clear()
        arb._recent_entity_writes.clear()
        hass.states.set(
            "light.mountain_view",
            "on",
            {"supported_color_modes": ["color_temp"], "brightness": 28},
            fire=False,
        )
        hass.states.set(
            "light.mountain_view",
            "on",
            {"supported_color_modes": ["color_temp"], "brightness": 102},
            context=Context(user_id=None),
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_COOLDOWN)
        self.assertFalse(ctrl.is_manual_override)
        self.assertIsNotNone(ctrl._cooldown_timer)

        # Cooldown expires cleanly -> OFF with zero leftover timers
        cooldown_cb = [
            fn for secs, fn in hass.pending_timers if secs == ctrl.cooldown_seconds
        ]
        self.assertGreaterEqual(len(cooldown_cb), 1)
        cooldown_cb[-1](datetime.now(UTC))
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_OFF)
        self.assertEqual(hass.states.get("light.mountain_view").state, "off")
        self.assertIsNone(ctrl._hold_timer)
        self.assertIsNone(ctrl._cooldown_timer)

        # 3. Real human brightness edit (user_id="human") during unoccupied COOLDOWN clears
        #    _cooldown_timer, enters manual_override, then hold expiry -> cooldown -> OFF cleanly!
        hass.states.set("binary_sensor.living_occ", "on")
        await hass.flush_tasks()
        hass.states.set("binary_sensor.living_occ", "off")
        await hass.flush_tasks()
        ctrl._hold_timer = None
        await ctrl._async_enter_cooldown()
        self.assertEqual(ctrl.room_state, STATE_COOLDOWN)
        self.assertIsNotNone(ctrl._cooldown_timer)

        arb._recent_contexts.clear()
        arb._recent_entity_writes.clear()
        hass.states.set(
            "light.mountain_view",
            "on",
            {"supported_color_modes": ["color_temp"], "brightness": 180},
            context=Context(user_id="human"),
        )
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_MANUAL_OVERRIDE)
        self.assertIsNone(ctrl._cooldown_timer)
        self.assertIsNotNone(ctrl._hold_timer)

        # Hold expires -> cooldown -> OFF
        await ctrl._async_enter_cooldown()
        self.assertEqual(ctrl.room_state, STATE_COOLDOWN)
        await ctrl._async_finish_cooldown()
        self.assertEqual(ctrl.room_state, STATE_OFF)
        self.assertEqual(hass.states.get("light.mountain_view").state, "off")
        self.assertIsNone(ctrl._hold_timer)
        self.assertIsNone(ctrl._cooldown_timer)

        # 4. Calling _async_enter_cooldown() when room is already OFF & unoccupied is a no-op
        await ctrl._async_enter_cooldown()
        self.assertEqual(ctrl.room_state, STATE_OFF)
        self.assertEqual(hass.states.get("light.mountain_view").state, "off")

        await ctrl.async_stop()

    async def test_onoff_lights_never_false_suppress_daylight_or_harvest_loop(
        self,
    ) -> None:
        """Non-dimmable relays must track 100% output and never trigger false daylight off."""
        hass = FakeHass()
        hass.area_registry.areas["badezimmer"] = FakeAreaEntry(
            "badezimmer", "Grosses Badezimmer"
        )
        hass.entity_registry.entities = {
            "binary_sensor.bad_occ": FakeEntityEntry(
                "binary_sensor.bad_occ",
                "binary_sensor",
                area_id="badezimmer",
                device_class="occupancy",
            ),
            "sensor.bad_lux": FakeEntityEntry(
                "sensor.bad_lux",
                "sensor",
                area_id="badezimmer",
                device_class="illuminance",
            ),
            "light.eingangslicht": FakeEntityEntry(
                "light.eingangslicht",
                "light",
                area_id="badezimmer",
                original_name="Grosses Bad",
            ),
            "light.shelly_bad": FakeEntityEntry(
                "light.shelly_bad",
                "light",
                area_id="badezimmer",
                original_name="Grosses Bad Shelly",
            ),
        }
        hass.states.set("sun.sun", "above_horizon", {"elevation": 9.4}, fire=False)
        hass.states.set(
            "weather.forecast_home",
            "rainy",
            {"cloud_coverage": 94.5},
            fire=False,
        )
        hass.states.set("binary_sensor.bad_occ", "off", fire=False)
        hass.states.set("sensor.bad_lux", "14.0", fire=False)
        hass.states.set(
            "light.eingangslicht",
            "off",
            {"supported_color_modes": ["onoff"]},
            fire=False,
        )
        hass.states.set(
            "light.shelly_bad",
            "off",
            {"supported_color_modes": ["onoff"]},
            fire=False,
        )

        clock = [time.monotonic()]
        fixed_now = datetime(2026, 12, 20, 14, 30, tzinfo=UTC)

        arb = LightArbitrator()
        ctrl = RoomController(
            hass,
            FakeConfigEntry(
                "e_bad_onoff", "Grosses Badezimmer", {CONF_AREA_ID: "badezimmer"}
            ),
            arb,
        )

        with (
            patch(
                "custom_components.lumina_mood.controller.time.monotonic",
                side_effect=lambda: clock[0],
            ),
            patch(
                "custom_components.lumina_mood.controller.dt_util.now",
                return_value=fixed_now,
            ),
        ):
            await ctrl.async_start()
            await hass.flush_tasks()
            self.assertEqual(ctrl.current_profile.name, "auto_golden")
            self.assertTrue(ctrl.daylight_control_enabled)
            self.assertTrue(ctrl.daylight_harvesting_enabled)

            # 1. Room occupied -> both on/off lights turn ON with true 1.0 effective brightness
            hass.states.set("binary_sensor.bad_occ", "on")
            await hass.flush_tasks()
            self.assertEqual(ctrl.room_state, STATE_ON)
            self.assertEqual(hass.states.get("light.eingangslicht").state, "on")
            self.assertEqual(hass.states.get("light.shelly_bad").state, "on")
            self.assertEqual(ctrl._last_applied_effective_brightness, 1.0)
            self.assertEqual(ctrl.diagnostic_attributes["effective_brightness_pct"], 100.0)

            initial_turn_on_calls = [
                c
                for c in hass.services.calls
                if c[0] == "light" and c[1] == "turn_on"
            ]
            self.assertEqual(len(initial_turn_on_calls), 2)

            # 2. Sensor jumps from 14 -> 450 lx and calibration fires -> learns 436.0 lx
            hass.states.set("sensor.bad_lux", "450.0")
            await hass.flush_tasks()
            cal_cbs = [fn for secs, fn in hass.pending_timers if secs == 5.0]
            self.assertEqual(len(cal_cbs), 1)
            cal_cbs[0](fixed_now)
            await hass.flush_tasks()
            self.assertAlmostEqual(ctrl.daylight_snapshot.estimated_light_lux, 436.0, places=1)

            # 3. 20 minutes of periodic ticks with 450 lx: no fake daylight, no harvesting loop!
            for _ in range(20):
                clock[0] += 60.0
                await ctrl._async_handle_periodic_tick()
                await hass.flush_tasks()
                self.assertLess(ctrl.daylight_snapshot.natural_lux, 25.0)
                self.assertFalse(ctrl.daylight_snapshot.sufficient)
                self.assertEqual(ctrl.room_state, STATE_ON)
                self.assertEqual(hass.states.get("light.eingangslicht").state, "on")
                self.assertEqual(hass.states.get("light.shelly_bad").state, "on")

            turn_on_calls_after = [
                c
                for c in hass.services.calls
                if c[0] == "light" and c[1] == "turn_on"
            ]
            self.assertEqual(len(turn_on_calls_after), 2)

            # 4. Vacate -> cooldown keeps effective brightness 1.0 -> finishes cleanly to OFF
            hass.states.set("binary_sensor.bad_occ", "off")
            await hass.flush_tasks()
            hold_cbs = [
                fn for secs, fn in hass.pending_timers if secs == ctrl.occupancy_hold_seconds
            ]
            self.assertEqual(len(hold_cbs), 1)
            hold_cbs[0](fixed_now)
            await hass.flush_tasks()
            self.assertEqual(ctrl.room_state, STATE_COOLDOWN)
            self.assertEqual(ctrl._last_applied_effective_brightness, 1.0)

            await ctrl._async_finish_cooldown()
            await hass.flush_tasks()
            self.assertEqual(ctrl.room_state, STATE_OFF)
            self.assertEqual(hass.states.get("light.eingangslicht").state, "off")
            self.assertEqual(hass.states.get("light.shelly_bad").state, "off")
            self.assertEqual(ctrl._last_applied_effective_brightness, 0.0)

            await ctrl.async_stop()

    async def test_mixed_and_primary_only_effective_brightness_and_cooldown_calibration(
        self,
    ) -> None:
        """Verify mixed room math, cooldown calibration brightness, and movie off-state."""
        hass = FakeHass()
        hass.area_registry.areas["kitchen"] = FakeAreaEntry("kitchen", "Wohnküche")
        hass.label_registry.labels["lumina_only_cook"] = FakeLabelEntry(
            "lumina_only_cook", "lumina_only_cook"
        )
        hass.entity_registry.entities = {
            "binary_sensor.k_occ": FakeEntityEntry(
                "binary_sensor.k_occ",
                "binary_sensor",
                area_id="kitchen",
                device_class="occupancy",
            ),
            "sensor.k_lux": FakeEntityEntry(
                "sensor.k_lux",
                "sensor",
                area_id="kitchen",
                device_class="illuminance",
            ),
            "light.k_dim1": FakeEntityEntry(
                "light.k_dim1",
                "light",
                area_id="kitchen",
                original_name="Ceiling 1",
            ),
            "light.k_dim2": FakeEntityEntry(
                "light.k_dim2",
                "light",
                area_id="kitchen",
                original_name="Ceiling 2",
            ),
            "light.k_relay": FakeEntityEntry(
                "light.k_relay",
                "light",
                area_id="kitchen",
                original_name="Ceiling Relay",
            ),
            "light.k_cook_strip": FakeEntityEntry(
                "light.k_cook_strip",
                "light",
                area_id="kitchen",
                original_name="Counter",
                labels={"lumina_only_cook"},
            ),
        }
        hass.states.set("sun.sun", "above_horizon", {"elevation": 9.4}, fire=False)
        hass.states.set("binary_sensor.k_occ", "on", fire=False)
        hass.states.set("sensor.k_lux", "100.0", fire=False)
        for dim_id in ("light.k_dim1", "light.k_dim2"):
            hass.states.set(
                dim_id, "off", {"supported_color_modes": ["color_temp"]}, fire=False
            )
        for relay_id in ("light.k_relay", "light.k_cook_strip"):
            hass.states.set(
                relay_id, "off", {"supported_color_modes": ["onoff"]}, fire=False
            )

        fixed_now = datetime(2026, 12, 20, 14, 30, tzinfo=UTC)
        arb = LightArbitrator()
        ctrl = RoomController(
            hass,
            FakeConfigEntry("e_mixed", "Wohnküche", {CONF_AREA_ID: "kitchen"}),
            arb,
        )
        with patch(
            "custom_components.lumina_mood.controller.dt_util.now",
            return_value=fixed_now,
        ):
            await ctrl.async_start()
            await hass.flush_tasks()

            # Trigger ON in auto_golden with harvesting active (raw_lux=100 -> scale < 1.0)
            hass.states.set("binary_sensor.k_occ", "on")
            await hass.flush_tasks()
            base_profile = ctrl.current_profile
            scale = ctrl.daylight_snapshot.harvesting_scale
            self.assertLess(scale, 1.0)
            harvested = base_profile.with_harvesting(scale)
            expected_mixed = (
                2 * (harvested.primary.brightness_pct / 100.0) + 1.0 + 0.0
            ) / 4.0
            self.assertAlmostEqual(
                ctrl._last_applied_effective_brightness, expected_mixed, places=4
            )

            # In MOOD_COOK all 4 lights (including on/off lumina_only_cook) are at 1.0
            await ctrl.async_set_mood(MOOD_COOK)
            await hass.flush_tasks()
            self.assertAlmostEqual(ctrl._last_applied_effective_brightness, 1.0, places=4)
            await ctrl.async_stop()

        # Part B: Primary-only dimmable room cooldown calibration & MOOD_MOVIE 0.0
        hass2 = FakeHass()
        hass2.area_registry.areas["p_only"] = FakeAreaEntry("p_only", "Studio")
        hass2.entity_registry.entities = {
            "binary_sensor.p_occ": FakeEntityEntry(
                "binary_sensor.p_occ",
                "binary_sensor",
                area_id="p_only",
                device_class="occupancy",
            ),
            "sensor.p_lux": FakeEntityEntry(
                "sensor.p_lux",
                "sensor",
                area_id="p_only",
                device_class="illuminance",
            ),
            "light.p_main": FakeEntityEntry(
                "light.p_main",
                "light",
                area_id="p_only",
                original_name="Main",
            ),
        }
        hass2.states.set("sun.sun", "below_horizon", {"elevation": -10.0}, fire=False)
        hass2.states.set("binary_sensor.p_occ", "off", fire=False)
        hass2.states.set("sensor.p_lux", "10.0", fire=False)
        hass2.states.set(
            "light.p_main", "off", {"supported_color_modes": ["color_temp"]}, fire=False
        )

        ctrl2 = RoomController(
            hass2,
            FakeConfigEntry("e_p_only", "Studio", {CONF_AREA_ID: "p_only"}),
            LightArbitrator(),
        )
        with patch(
            "custom_components.lumina_mood.controller.dt_util.now",
            return_value=fixed_now,
        ):
            await ctrl2.async_start()
            await hass2.flush_tasks()
            hass2.states.set("binary_sensor.p_occ", "on")
            await hass2.flush_tasks()
            full_frac = ctrl2.current_profile.primary.brightness_pct / 100.0
            self.assertAlmostEqual(
                ctrl2._last_applied_effective_brightness, full_frac, places=4
            )

            # Clear any initial calibration timer
            hass2.pending_timers.clear()

            # Vacate -> enter cooldown -> effective brightness drops to cooldown fraction
            hass2.states.set("binary_sensor.p_occ", "off")
            await hass2.flush_tasks()
            hass2.pending_timers.clear()
            await ctrl2._async_enter_cooldown()
            await hass2.flush_tasks()
            cool_frac = (
                ctrl2.current_profile.for_cooldown().primary.brightness_pct / 100.0
            )
            self.assertAlmostEqual(
                ctrl2._last_applied_effective_brightness, cool_frac, places=4
            )

            # Turn off from cooldown -> calibration uses cool_frac, not stale full_frac!
            hass2.states.set("sensor.p_lux", "110.0")
            await hass2.flush_tasks()
            hass2.pending_timers.clear()
            await ctrl2._async_finish_cooldown()
            await hass2.flush_tasks()
            hass2.states.set("sensor.p_lux", "10.0")
            await hass2.flush_tasks()
            cal_cbs = [fn for secs, fn in hass2.pending_timers if secs == 5.0]
            self.assertEqual(len(cal_cbs), 1)
            cal_cbs[0](fixed_now)
            await hass2.flush_tasks()
            expected_full_lux = 100.0 / cool_frac
            self.assertAlmostEqual(
                ctrl2.daylight_snapshot.estimated_light_lux, expected_full_lux, delta=0.5
            )

            # MOOD_MOVIE keeps primary OFF -> effective brightness 0.0 & lights_on=False
            hass2.states.set("binary_sensor.p_occ", "on")
            await hass2.flush_tasks()
            await ctrl2.async_set_mood(MOOD_MOVIE)
            await hass2.flush_tasks()
            self.assertEqual(ctrl2._last_applied_effective_brightness, 0.0)
            self.assertEqual(ctrl2._daylight._active_brightness_fraction, 0.0)
            self.assertIsNone(ctrl2._daylight._lights_on_since_ts)

            await ctrl2.async_stop()

    async def test_reboot_with_lights_already_on_does_not_corrupt_calibration(
        self,
    ) -> None:
        """Activating when lights are physically on must not schedule zero-delta calibration."""
        hass = FakeHass()
        hass.area_registry.areas["badezimmer"] = FakeAreaEntry(
            "badezimmer", "Grosses Badezimmer"
        )
        hass.entity_registry.entities = {
            "binary_sensor.bad_occ": FakeEntityEntry(
                "binary_sensor.bad_occ",
                "binary_sensor",
                area_id="badezimmer",
                device_class="occupancy",
            ),
            "sensor.bad_lux": FakeEntityEntry(
                "sensor.bad_lux",
                "sensor",
                area_id="badezimmer",
                device_class="illuminance",
            ),
            "light.eingangslicht": FakeEntityEntry(
                "light.eingangslicht",
                "light",
                area_id="badezimmer",
                original_name="Grosses Bad",
            ),
        }
        hass.storage["lumina_mood_calibration_e_reboot_bad"] = {
            "estimated_light_lux": 441.3
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -10.0}, fire=False)
        hass.states.set("binary_sensor.bad_occ", "on", fire=False)
        hass.states.set("sensor.bad_lux", "432.9", fire=False)
        hass.states.set(
            "light.eingangslicht",
            "on",
            {"supported_color_modes": ["onoff"]},
            fire=False,
        )

        ctrl = RoomController(
            hass,
            FakeConfigEntry(
                "e_reboot_bad", "Grosses Badezimmer", {CONF_AREA_ID: "badezimmer"}
            ),
            LightArbitrator(),
        )
        await ctrl.async_start()
        await hass.flush_tasks()
        self.assertAlmostEqual(ctrl.daylight_snapshot.estimated_light_lux, 441.3, places=1)

        # Room activates after restart while light is already physically ON at 432.9 lx
        hass.states.set("binary_sensor.bad_occ", "on")
        await hass.flush_tasks()
        self.assertEqual(ctrl.room_state, STATE_ON)
        cal_cbs = [fn for secs, fn in hass.pending_timers if secs == 5.0]
        self.assertEqual(cal_cbs, [])
        self.assertAlmostEqual(ctrl.daylight_snapshot.estimated_light_lux, 441.3, places=1)

        # Also verify turn-off calibration is skipped when lights are already physically OFF
        hass.states.set(
            "light.eingangslicht",
            "off",
            {"supported_color_modes": ["onoff"]},
            fire=False,
        )
        hass.pending_timers.clear()
        await ctrl._async_turn_off_room(force=False, target_state=STATE_OFF)
        cal_cbs_off = [fn for secs, fn in hass.pending_timers if secs == 5.0]
        self.assertEqual(cal_cbs_off, [])
        self.assertAlmostEqual(ctrl.daylight_snapshot.estimated_light_lux, 441.3, places=1)

        await ctrl.async_stop()

    async def test_hub_faker_mode_lifecycle_isolation_and_priorities(self) -> None:
        """Faker Mode simulates presence across eligible rooms while isolating room state."""
        import random as _random

        hass = FakeHass()
        hass.label_registry.labels = {
            "lbl_no_relax": FakeLabelEntry("lbl_no_relax", "lumina_no_relax"),
            "lbl_no_night": FakeLabelEntry("lbl_no_night", "lumina_no_night"),
            "lbl_no_faker": FakeLabelEntry("lbl_no_faker", "lumina_no_faker"),
            "lbl_virtual": FakeLabelEntry("lbl_virtual", "virtual"),
        }
        hass.area_registry.areas["living"] = FakeAreaEntry("living", "Wohnzimmer")
        hass.area_registry.areas["bedroom"] = FakeAreaEntry(
            "bedroom", "Schlafzimmer", labels={"lbl_no_night"}
        )
        hass.area_registry.areas["server"] = FakeAreaEntry(
            "server", "Server", labels={"lbl_virtual"}
        )
        hass.area_registry.areas["secret"] = FakeAreaEntry(
            "secret", "Gallery", labels={"lbl_no_faker"}
        )
        hass.area_registry.areas["excluded_opt"] = FakeAreaEntry("excluded_opt", "Lounge")
        hass.entity_registry.entities = {
            "binary_sensor.living_occ": FakeEntityEntry(
                "binary_sensor.living_occ",
                "binary_sensor",
                area_id="living",
                device_class="occupancy",
            ),
            "binary_sensor.living_door": FakeEntityEntry(
                "binary_sensor.living_door",
                "binary_sensor",
                area_id="living",
                device_class="door",
            ),
            "sensor.living_lux": FakeEntityEntry(
                "sensor.living_lux",
                "sensor",
                area_id="living",
                device_class="illuminance",
            ),
            "light.living_main": FakeEntityEntry(
                "light.living_main",
                "light",
                area_id="living",
                original_name="Main",
                labels={"lbl_no_relax"},
            ),
            "light.living_lamp": FakeEntityEntry(
                "light.living_lamp",
                "light",
                area_id="living",
                original_name="Floor Lamp",
            ),
            "light.bed_main": FakeEntityEntry(
                "light.bed_main", "light", area_id="bedroom", original_name="Ceiling"
            ),
            "light.server_main": FakeEntityEntry(
                "light.server_main", "light", area_id="server", original_name="Rack"
            ),
            "light.secret_main": FakeEntityEntry(
                "light.secret_main", "light", area_id="secret", original_name="Art"
            ),
            "light.lounge_main": FakeEntityEntry(
                "light.lounge_main",
                "light",
                area_id="excluded_opt",
                original_name="Lounge",
            ),
        }
        hass.states.set("sun.sun", "below_horizon", {"elevation": -20.0}, fire=False)
        hass.states.set("binary_sensor.living_occ", "off", fire=False)
        hass.states.set("binary_sensor.living_door", "off", fire=False)
        hass.states.set("sensor.living_lux", "5.0", fire=False)
        for lid in (
            "light.living_main",
            "light.living_lamp",
            "light.bed_main",
            "light.server_main",
            "light.secret_main",
            "light.lounge_main",
        ):
            hass.states.set(lid, "off", {"supported_color_modes": ["color_temp"]}, fire=False)

        arb = LightArbitrator()
        ctrl_living = RoomController(
            hass, FakeConfigEntry("e_liv", "Wohnzimmer", {CONF_AREA_IDS: ["living"]}), arb
        )
        ctrl_bed = RoomController(
            hass, FakeConfigEntry("e_bed", "Schlafzimmer", {CONF_AREA_IDS: ["bedroom"]}), arb
        )
        ctrl_server = RoomController(
            hass, FakeConfigEntry("e_srv", "Server", {CONF_AREA_IDS: ["server"]}), arb
        )
        ctrl_secret = RoomController(
            hass, FakeConfigEntry("e_sec", "Gallery", {CONF_AREA_IDS: ["secret"]}), arb
        )
        ctrl_opt = RoomController(
            hass,
            FakeConfigEntry("e_opt", "Lounge", {CONF_AREA_IDS: ["excluded_opt"]}),
            arb,
        )
        hub = HubController(
            hass,
            FakeConfigEntry(
                "e_hub",
                "Lumina Home",
                {CONF_ENTRY_TYPE: ENTRY_TYPE_HUB, CONF_NAME: "Lumina Home"},
                options={CONF_FAKER_EXCLUDED_AREAS: ["excluded_opt"]},
            ),
            arb,
        )
        hub._faker_engine._rng = _random.Random(12345)

        for room in (ctrl_living, ctrl_bed, ctrl_server, ctrl_secret, ctrl_opt):
            await room.async_start()
        await hub.async_start()
        for room in (ctrl_living, ctrl_bed, ctrl_server, ctrl_secret, ctrl_opt):
            hub.attach_room(room)

        self.assertTrue(ctrl_server.is_faker_excluded_by_area)
        self.assertTrue(ctrl_secret.is_faker_excluded_by_area)
        self.assertFalse(ctrl_living.is_faker_excluded_by_area)

        # Keep Living Room in MOOD_DAY before Faker starts; Faker must preserve it!
        await ctrl_living.async_set_mood(MOOD_DAY)

        evening_now = datetime(2026, 12, 21, 19, 30, tzinfo=UTC)
        with patch("custom_components.lumina_mood.hub.dt_util.now", return_value=evening_now), patch(
            "custom_components.lumina_mood.controller.dt_util.now", return_value=evening_now
        ):
            # 1. Enable Faker during evening -> Living Room lights up in STATE_FAKER;
            #    excluded areas (virtual, lumina_no_faker, hub option) stay OFF.
            await hub.async_set_faker_mode(True)
            await hass.flush_tasks()

            self.assertTrue(hub.faker_mode)
            self.assertEqual(hub.home_status, HUB_STATUS_FAKER)
            self.assertEqual(hub.faker_phase, "evening")
            self.assertIsNotNone(hub.faker_summary)
            self.assertIsNotNone(hub._faker_timer)

            self.assertEqual(ctrl_living.room_state, STATE_FAKER)
            self.assertTrue(ctrl_living.is_faker_active)
            self.assertTrue(ctrl_living.is_faker_lit)
            self.assertTrue(ctrl_living.is_lights_active)
            self.assertEqual(ctrl_living.mood, MOOD_DAY)  # Never mutated!

            self.assertEqual(ctrl_server.room_state, STATE_OFF)
            self.assertEqual(ctrl_secret.room_state, STATE_OFF)
            self.assertEqual(ctrl_opt.room_state, STATE_OFF)
            self.assertEqual(hass.states.get("light.server_main").state, "off")
            self.assertEqual(hass.states.get("light.secret_main").state, "off")
            self.assertEqual(hass.states.get("light.lounge_main").state, "off")

            # Verify no self-illumination calibration timer was scheduled during Faker
            self.assertEqual([fn for secs, fn in hass.pending_timers if secs == 5.0], [])

            # 2. Verify simulated mood respects lumina_no_relax on light.living_main
            await ctrl_living.async_set_faker(True, lit=True, mood=MOOD_RELAX)
            self.assertEqual(hass.states.get("light.living_main").state, "off")
            self.assertEqual(hass.states.get("light.living_lamp").state, "on")
            self.assertEqual(ctrl_living.mood, MOOD_DAY)

            # 3. Verify simulated mood respects area lumina_no_night on bedroom
            await ctrl_bed.async_set_faker(True, lit=True, mood=MOOD_NIGHT)
            self.assertEqual(hass.states.get("light.bed_main").state, "off")

            # 4. Real occupancy, door opening, manual light toggle, and daylight updates
            #    must NOT overwrite STATE_FAKER!
            hass.states.set("binary_sensor.living_occ", "on")
            hass.states.set("binary_sensor.living_door", "on")
            arb._recent_contexts.clear()
            arb._recent_entity_writes.clear()
            hass.states.set(
                "light.living_lamp",
                "on",
                {"supported_color_modes": ["color_temp"], "brightness": 220},
                context=Context(user_id="human"),
            )
            await ctrl_living.async_set_mood(MOOD_CLEAN)
            await hass.flush_tasks()
            self.assertEqual(ctrl_living.room_state, STATE_FAKER)
            self.assertFalse(ctrl_living.is_manual_override)
            self.assertEqual(ctrl_living.mood, MOOD_CLEAN)  # stored mood updated silently

            # 5. Emergency Mode overrides Faker temporarily and resumes Faker when cleared
            await hub.async_set_emergency_mode(True)
            await hass.flush_tasks()
            self.assertEqual(hub.home_status, HUB_STATUS_EMERGENCY)
            self.assertTrue(hub.faker_mode)
            self.assertIsNone(hub._faker_timer)
            self.assertEqual(ctrl_living.room_state, STATE_EMERGENCY)

            await hub.async_set_emergency_mode(False)
            await hass.flush_tasks()
            self.assertEqual(hub.home_status, HUB_STATUS_FAKER)
            self.assertIsNotNone(hub._faker_timer)
            self.assertEqual(ctrl_living.room_state, STATE_FAKER)

            # 6. Night Mode disables Faker cleanly
            await hub.async_set_night_mode(True)
            await hass.flush_tasks()
            self.assertFalse(hub.faker_mode)
            self.assertEqual(hub.home_status, HUB_STATUS_NIGHT)
            self.assertIsNone(hub._faker_timer)
            self.assertFalse(ctrl_living.is_faker_active)

            # 7. Home Mood / All Lights / All Automation(False) / Resume All disable Faker
            for exit_action in (
                lambda: hub.async_set_home_mood(MOOD_AUTO),
                lambda: hub.async_set_all_lights(True),
                lambda: hub.async_set_all_automation(False),
                hub.async_resume_all_auto,
            ):
                await hub.async_set_faker_mode(True)
                await hass.flush_tasks()
                self.assertTrue(hub.faker_mode)
                await exit_action()
                await hass.flush_tasks()
                self.assertFalse(hub.faker_mode)
                self.assertIsNone(hub._faker_timer)
                self.assertFalse(ctrl_living.is_faker_active)

            # 8. Turning Faker OFF restores unoccupied rooms to OFF cleanly
            hass.states.set("binary_sensor.living_occ", "off")
            await hass.flush_tasks()
            await hub.async_set_faker_mode(True)
            await hass.flush_tasks()
            await hub.async_set_faker_mode(False)
            await hass.flush_tasks()
            self.assertEqual(ctrl_living.room_state, STATE_OFF)
            self.assertEqual(hass.states.get("light.living_lamp").state, "off")
            self.assertEqual([fn for secs, fn in hass.pending_timers if secs == 5.0], [])

        # 9. restore_faker_mode(True) schedules deferred startup step; async_stop cancels it
        hass.pending_timers.clear()
        hub.restore_faker_mode(True)
        self.assertTrue(hub.faker_mode)
        self.assertEqual([secs for secs, _fn in hass.pending_timers], [3.0])
        await hub.async_stop()
        self.assertIsNone(hub._faker_timer)
        self.assertEqual(hass.pending_timers, [])

        for room in (ctrl_living, ctrl_bed, ctrl_server, ctrl_secret, ctrl_opt):
            await room.async_stop()


if __name__ == "__main__":
    unittest.main()
