"""Live Home Assistant Core integration test harness for Lumina Mood.

Boots a real, pristine Home Assistant Core instance against a temporary config
directory containing `custom_components/lumina_mood`, seeds real Area, Label,
Entity, and ConfigEntry registries, and verifies:
  1. Clean startup with zero ERROR/CRITICAL logs or event-loop blocking warnings.
  2. Lumina Mood config entry reaches `LOADED` with all expected entities.
  3. Multi-area auto-discovery + HA Label classification (`Lumina Accent` / `Lumina Ignore`)
     + entry-only door sensor discovery work against real HA registries.
  4. MainThread remains responsive (<250ms) during a 200-event registry burst
     (regression guard for the v0.3.0 event-loop starvation bug).
  5. Live domain services (`set_mood`, `snooze`, `resume_auto`, `recalibrate`) work.
  6. Real Config Flow + Options Flow succeed end-to-end.
  7. Config entry unloads and Home Assistant shuts down cleanly.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from homeassistant import bootstrap
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from homeassistant.runner import RuntimeConfig

DOMAIN = "lumina_mood"

CONFIGURATION_YAML = """\
homeassistant:
  name: Lumina Test Home
  unit_system: metric
  time_zone: UTC

sun:

input_boolean:
  kitchen_motion_input:
    name: Kitchen Motion Input
    initial: false
  kitchen_door_input:
    name: Kitchen Door Input
    initial: false
  balcony_door_input:
    name: Balcony Door Input
    initial: false
  ceiling_light_state:
    name: Ceiling Light State
    initial: false
  lamp_light_state:
    name: Lamp Light State
    initial: false
  strip_light_state:
    name: Strip Light State
    initial: false
  ignored_light_state:
    name: Ignored Light State
    initial: false

input_number:
  kitchen_lux_input:
    name: Kitchen Lux Input
    min: 0
    max: 10000
    initial: 20

template:
  - binary_sensor:
      - name: "Kitchen Occupancy"
        unique_id: "test_kitchen_occupancy"
        device_class: occupancy
        state: "{{ is_state('input_boolean.kitchen_motion_input', 'on') }}"
      - name: "Kitchen Door"
        unique_id: "test_kitchen_door"
        device_class: door
        state: "{{ is_state('input_boolean.kitchen_door_input', 'on') }}"
      - name: "Kitchen Balcony Door"
        unique_id: "test_kitchen_balcony_door"
        device_class: door
        state: "{{ is_state('input_boolean.balcony_door_input', 'on') }}"
  - sensor:
      - name: "Kitchen Illuminance"
        unique_id: "test_kitchen_illuminance"
        device_class: illuminance
        unit_of_measurement: "lx"
        state: "{{ states('input_number.kitchen_lux_input') }}"
  - light:
      - name: "Kitchen Ceiling"
        unique_id: "test_kitchen_ceiling"
        state: "{{ is_state('input_boolean.ceiling_light_state', 'on') }}"
        turn_on:
          - action: input_boolean.turn_on
            target:
              entity_id: input_boolean.ceiling_light_state
        turn_off:
          - action: input_boolean.turn_off
            target:
              entity_id: input_boolean.ceiling_light_state
      - name: "Dining Table Lamp"
        unique_id: "test_dining_table_lamp"
        state: "{{ is_state('input_boolean.lamp_light_state', 'on') }}"
        turn_on:
          - action: input_boolean.turn_on
            target:
              entity_id: input_boolean.lamp_light_state
        turn_off:
          - action: input_boolean.turn_off
            target:
              entity_id: input_boolean.lamp_light_state
      - name: "Dining Wall Bar"
        unique_id: "test_dining_wall_bar"
        state: "{{ is_state('input_boolean.strip_light_state', 'on') }}"
        turn_on:
          - action: input_boolean.turn_on
            target:
              entity_id: input_boolean.strip_light_state
        turn_off:
          - action: input_boolean.turn_off
            target:
              entity_id: input_boolean.strip_light_state
      - name: "Kitchen Printer LED"
        unique_id: "test_kitchen_printer_led"
        state: "{{ is_state('input_boolean.ignored_light_state', 'on') }}"
        turn_on:
          - action: input_boolean.turn_on
            target:
              entity_id: input_boolean.ignored_light_state
        turn_off:
          - action: input_boolean.turn_off
            target:
              entity_id: input_boolean.ignored_light_state

logger:
  default: warning
  logs:
    custom_components.lumina_mood: info
"""


# Optional host OS media library messages HA Core emits on minimal Linux/CI runners
IGNORED_HOST_ENV_ERRORS: tuple[str, ...] = (
    "[haffmpeg.core] FFmpeg fails",
    "Error loading libturbojpeg",
)


class LogCaptureHandler(logging.Handler):
    """Collect ERROR/CRITICAL logs and blocking/lumina warnings during the run."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.errors: list[str] = []
        self.lumina_warnings: list[str] = []
        self.blocking_warnings: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        if record.levelno >= logging.ERROR and not any(
            ignored in msg for ignored in IGNORED_HOST_ENV_ERRORS
        ):
            self.errors.append(msg)
        if (
            ("lumina_mood" in record.name or "lumina_mood" in msg)
            and record.levelno >= logging.WARNING
            and "We found a custom integration lumina_mood which has not been tested"
            not in msg
        ):
            self.lumina_warnings.append(msg)
        if "Detected blocking call" in msg or "is taking over" in msg:
            self.blocking_warnings.append(msg)


def write_seed_config(config_dir: Path) -> None:
    """Write minimal pristine configuration.yaml into the temporary config dir."""
    (config_dir / "configuration.yaml").write_text(CONFIGURATION_YAML, encoding="utf-8")


async def _wait_for_condition(
    predicate: Any,
    *,
    timeout: float = 15.0,
    interval: float = 0.1,
    description: str = "condition",
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(interval)
    raise AssertionError(f"Timed out waiting for {description} after {timeout:.1f}s")


async def run_integration_test(config_dir: Path) -> None:
    """Boot real Home Assistant Core and run end-to-end assertions."""
    write_seed_config(config_dir)

    capture = LogCaptureHandler()
    capture.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    root_logger = logging.getLogger()
    root_logger.addHandler(capture)

    t0 = time.monotonic()
    runtime_cfg = RuntimeConfig(
        config_dir=str(config_dir),
        skip_pip=True,
        skip_pip_packages=set(),
        recovery_mode=False,
        verbose=False,
        log_rotate_days=None,
        log_file=None,
        log_no_color=True,
        debug=False,
        open_ui=False,
        safe_mode=False,
    )

    print("  [1/7] Bootstrapping pristine Home Assistant Core...")
    hass: HomeAssistant | None = await bootstrap.async_setup_hass(runtime_cfg)
    if hass is None:
        raise AssertionError("bootstrap.async_setup_hass returned None")

    try:
        await hass.async_start()
        await hass.async_block_till_done()
        boot_elapsed = time.monotonic() - t0
        print(f"        HA Core booted cleanly in {boot_elapsed:.2f}s")
        assert hass.is_running, "Home Assistant is not running after async_start()"

        # 2. Seed real Home Assistant Areas, Labels, and assign template entities
        print("  [2/7] Creating Areas (Kitchen + Dining Room) & HA Labels...")
        area_reg = ar.async_get(hass)
        kitchen = area_reg.async_create("Kitchen")
        dining = area_reg.async_create("Dining Room")

        label_reg = lr.async_get(hass)
        lbl_accent = label_reg.async_create("Lumina Accent")
        lbl_ignore = label_reg.async_create("Lumina Ignore")
        lbl_no_tv = label_reg.async_create("Lumina No TV")

        ent_reg = er.async_get(hass)
        assignments: dict[str, tuple[str, set[str]]] = {
            "binary_sensor.kitchen_occupancy": (kitchen.id, set()),
            "binary_sensor.kitchen_door": (kitchen.id, set()),
            "binary_sensor.kitchen_balcony_door": (kitchen.id, {lbl_ignore.label_id}),
            "sensor.kitchen_illuminance": (kitchen.id, set()),
            "light.kitchen_ceiling": (kitchen.id, {lbl_no_tv.label_id}),
            "light.dining_table_lamp": (dining.id, set()),
            "light.dining_wall_bar": (dining.id, {lbl_accent.label_id}),
            "light.kitchen_printer_led": (kitchen.id, {lbl_ignore.label_id}),
        }
        for eid, (aid, labels) in assignments.items():
            if ent_reg.async_get(eid) is None:
                print("Registered entities:", sorted(ent_reg.entities.keys()))
                print("Captured errors:", capture.errors)
                raise AssertionError(f"Template entity missing: {eid}")
            ent_reg.async_update_entity(eid, area_id=aid, labels=labels)
        await hass.async_block_till_done()

        # 3. Run real Config Flow (menu -> room, then Central Home Controller!)
        print("  [3/7] Running real Lumina Mood Config Flow (Room + Central Home Controller)...")
        flow_init = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}
        )
        assert flow_init["type"] == "menu", f"Unexpected flow init: {flow_init}"
        room_form = await hass.config_entries.flow.async_configure(
            flow_init["flow_id"],
            user_input={"next_step_id": "room"},
        )
        assert room_form["type"] == "form", f"Unexpected room form: {room_form}"
        flow_result = await hass.config_entries.flow.async_configure(
            room_form["flow_id"],
            user_input={"area_ids": [kitchen.id, dining.id]},
        )
        assert flow_result["type"] == "create_entry", f"Config flow failed: {flow_result}"
        assert flow_result["title"] == "Kitchen & Dining Room", (
            f"Unexpected auto title: {flow_result['title']}"
        )
        entry = flow_result["result"]
        await hass.async_block_till_done()

        assert entry.state is ConfigEntryState.LOADED, (
            f"ConfigEntry did not load cleanly: {entry.state}"
        )

        # Verify Central Home Controller was auto-discovered and confirm it in 1 click!
        disc_flows = [
            f
            for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
            if f["context"].get("source") == "integration_discovery"
        ]
        assert len(disc_flows) == 1, f"Expected 1 hub discovery flow, got {disc_flows}"
        hub_result = await hass.config_entries.flow.async_configure(
            disc_flows[0]["flow_id"],
            user_input={"name": "Lumina Home"},
        )
        assert hub_result["type"] == "create_entry", f"Hub config flow failed: {hub_result}"
        hub_entry = hub_result["result"]
        await hass.async_block_till_done()
        assert hub_entry.state is ConfigEntryState.LOADED, (
            f"Hub ConfigEntry did not load cleanly: {hub_entry.state}"
        )

        # 4. Verify all entities + Managed Lights & Active Sensors auto-discovery
        print("  [4/7] Verifying all 23 entities, auto-discovery, and HA Label tags...")
        lumina_entities = [
            e for e in ent_reg.entities.values() if e.config_entry_id == entry.entry_id
        ]
        assert len(lumina_entities) >= 22, (
            f"Expected >= 22 Lumina entities, found {len(lumina_entities)}"
        )

        managed_lights = hass.states.get("sensor.kitchen_dining_room_lumina_managed_lights")
        active_sensors = hass.states.get("sensor.kitchen_dining_room_lumina_active_sensors")
        occ_sensors = hass.states.get("sensor.kitchen_dining_room_lumina_occupancy_sensors")
        door_sensors = hass.states.get("sensor.kitchen_dining_room_lumina_door_sensors")
        lux_sensors = hass.states.get("sensor.kitchen_dining_room_lumina_illuminance_sensors")
        lighting_state = hass.states.get("sensor.kitchen_dining_room_lumina_lighting_state")
        assert managed_lights is not None, "Managed Lights sensor not found"
        assert active_sensors is not None, "Active Sensors sensor not found"
        assert occ_sensors is not None, "Occupancy Sensors sensor not found"
        assert door_sensors is not None, "Door Sensors sensor not found"
        assert lux_sensors is not None, "Illuminance Sensors sensor not found"
        assert lighting_state is not None, "Lighting State sensor not found"

        ml_attrs = managed_lights.attributes
        as_attrs = active_sensors.attributes
        print(f"        Managed Lights:      {managed_lights.state}")
        print(f"        Occupancy Sensors:   {occ_sensors.state}")
        print(f"        Door Sensors:        {door_sensors.state}")
        print(f"        Illuminance Sensors: {lux_sensors.state}")

        assert "kitchen_ceiling [P:" in managed_lights.state, managed_lights.state
        assert "dining_table_lamp [S:" in managed_lights.state, managed_lights.state
        assert "dining_wall_bar [A:" in managed_lights.state, managed_lights.state
        assert "kitchen_occupancy:" in occ_sensors.state, occ_sensors.state
        assert "kitchen_door:" in door_sensors.state, door_sensors.state
        assert "kitchen_illuminance:" in lux_sensors.state, lux_sensors.state

        assert ml_attrs["primary_lights"] == ["light.kitchen_ceiling"], ml_attrs
        assert ml_attrs["secondary_lights"] == ["light.dining_table_lamp"], ml_attrs
        assert ml_attrs["accent_lights"] == ["light.dining_wall_bar"], ml_attrs
        assert ml_attrs["tv_off_lights"] == ["light.kitchen_ceiling"], ml_attrs
        assert lighting_state.attributes["tv_off_lights"] == ["light.kitchen_ceiling"], (
            lighting_state.attributes
        )
        assert lighting_state.attributes["tv_on"] is False, lighting_state.attributes
        assert "light.kitchen_printer_led" in ml_attrs["excluded_lights"], ml_attrs
        assert "label:" in ml_attrs["classification"]["light.dining_wall_bar"], ml_attrs
        assert len(ml_attrs["lights"]) == 3, ml_attrs
        assert all(
            {"entity_id", "name", "role", "state", "available"}.issubset(item)
            for item in ml_attrs["lights"]
        ), ml_attrs["lights"]
        assert len(ml_attrs["summary"]) == 3, ml_attrs["summary"]

        assert as_attrs["occupancy_sensors"] == ["binary_sensor.kitchen_occupancy"], as_attrs
        assert as_attrs["door_sensors"] == ["binary_sensor.kitchen_door"], as_attrs
        assert "binary_sensor.kitchen_balcony_door" not in as_attrs["door_sensors"], as_attrs
        assert as_attrs["illuminance_sensors"] == ["sensor.kitchen_illuminance"], as_attrs
        assert len(as_attrs["sensors"]) == 3, as_attrs
        sensor_by_id = {item["entity_id"]: item for item in as_attrs["sensors"]}
        assert sensor_by_id["binary_sensor.kitchen_occupancy"]["kind"] == "occupancy"
        assert sensor_by_id["binary_sensor.kitchen_door"]["kind"] == "door"
        assert sensor_by_id["sensor.kitchen_illuminance"]["state"].endswith("lx")
        assert len(as_attrs["summary"]) == 3, as_attrs["summary"]

        # 5. Verify Room & Hub Options Flows load cleanly against real HA Core
        print("  [5/7] Verifying Room & Hub Options Flows + Hub entities + Frontend WS API...")
        hub_entities = [
            e for e in ent_reg.entities.values() if e.config_entry_id == hub_entry.entry_id
        ]
        assert len(hub_entities) == 10, (
            f"Expected 10 Hub entities, found {len(hub_entities)}: {[e.entity_id for e in hub_entities]}"
        )
        hub_rooms = hass.states.get("sensor.lumina_home_controlled_rooms")
        assert hub_rooms is not None and "Kitchen & Dining Room" in hub_rooms.state, hub_rooms
        print(f"        Central Hub Rooms:   {hub_rooms.state}")

        ws_handlers = hass.data.get("websocket_api", {})
        assert "lumina_mood/get_rooms" in ws_handlers, (
            f"WS command lumina_mood/get_rooms missing from {sorted(ws_handlers)}"
        )
        from custom_components.lumina_mood.frontend import build_rooms_payload

        ws_payload = build_rooms_payload(hass)
        assert ws_payload["hub"] is not None, ws_payload
        hub_ent_map = ws_payload["hub"]["entities"]
        for req_key in (
            "night_mode",
            "faker_mode",
            "emergency_mode",
            "home_mood",
            "all_lights",
            "all_automation",
            "home_status",
            "controlled_rooms",
        ):
            assert req_key in hub_ent_map, f"Hub key {req_key} missing: {hub_ent_map}"
        assert len(ws_payload["rooms"]) == 1, ws_payload
        room_payload = ws_payload["rooms"][0]
        assert room_payload["name"] == "Kitchen & Dining Room", room_payload
        room_ent_map = room_payload["entities"]
        for req_key in (
            "lighting_state",
            "mood",
            "room_lights",
            "automation",
            "night_lock",
            "managed_lights",
            "active_sensors",
            "occupancy_hold",
            "dark_threshold",
        ):
            assert req_key in room_ent_map, f"Room key {req_key} missing: {room_ent_map}"
        print(
            f"        Frontend WS Payload: 1 hub ({len(hub_ent_map)} keys), "
            f"1 room ({len(room_ent_map)} keys)"
        )

        opt_init = await hass.config_entries.options.async_init(entry.entry_id)
        assert opt_init["type"] == "form", f"Options flow failed to open: {opt_init}"
        hass.config_entries.options.async_abort(opt_init["flow_id"])

        hub_opt_init = await hass.config_entries.options.async_init(hub_entry.entry_id)
        assert hub_opt_init["type"] == "form", f"Hub Options flow failed to open: {hub_opt_init}"
        hass.config_entries.options.async_abort(hub_opt_init["flow_id"])

        # 6. Regression test: 200-event registry burst must NOT stall MainThread!
        print("  [6/7] Stress-testing MainThread with 200 burst registry events + live services...")
        burst_start = time.monotonic()
        for i in range(200):
            hass.bus.async_fire(
                er.EVENT_ENTITY_REGISTRY_UPDATED,
                {
                    "action": "update",
                    "entity_id": f"light.synthetic_z2m_{i}",
                    "changes": {"area_id": kitchen.id},
                },
            )
        await asyncio.sleep(0)  # yield once to event loop
        burst_elapsed_ms = (time.monotonic() - burst_start) * 1000.0
        print(f"        200 registry events handled in {burst_elapsed_ms:.1f}ms (MainThread responsive)")
        assert burst_elapsed_ms < 250.0, (
            f"MainThread took {burst_elapsed_ms:.1f}ms on registry burst (event-loop stall!)"
        )

        # Test live door entry trigger & domain services
        await hass.services.async_call(
            DOMAIN, "set_mood", {"mood": "movie"}, blocking=True
        )
        mood_state = hass.states.get("select.kitchen_dining_room_lumina_mood")
        assert mood_state is not None and mood_state.state == "movie", mood_state

        await hass.services.async_call(
            DOMAIN, "snooze", {"minutes": 30}, blocking=True
        )
        assert (
            hass.states.get("binary_sensor.kitchen_dining_room_lumina_snoozed").state
            == "on"
        )

        await hass.services.async_call(DOMAIN, "resume_auto", {}, blocking=True)
        assert (
            hass.states.get("binary_sensor.kitchen_dining_room_lumina_snoozed").state
            == "off"
        )

        await hass.services.async_call(DOMAIN, "recalibrate", {}, blocking=True)

        # Trigger live door opening (off -> on) and verify lights turn ON!
        await hass.services.async_call(
            "input_boolean",
            "turn_on",
            {"entity_id": "input_boolean.kitchen_door_input"},
            blocking=True,
        )
        await hass.async_block_till_done()
        await _wait_for_condition(
            lambda: (
                (st := hass.states.get("sensor.kitchen_dining_room_lumina_lighting_state"))
                is not None
                and st.state == "on"
            ),
            timeout=5.0,
            description="door entry lighting activation",
        )
        # In movie mood, secondary & accent lights are ON while primary ceiling stays OFF
        assert hass.states.get("light.dining_table_lamp").state == "on"
        assert hass.states.get("light.dining_wall_bar").state == "on"
        assert hass.states.get("light.kitchen_printer_led").state == "off"

        # Test Central Hub Night Mode & Emergency Mode live!
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.lumina_home_night_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("sensor.lumina_home_home_status").state == "night"
        assert hass.states.get("select.kitchen_dining_room_lumina_mood").state == "night"

        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.lumina_home_emergency_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("sensor.lumina_home_home_status").state == "emergency"
        assert hass.states.get("sensor.kitchen_dining_room_lumina_lighting_state").state == "emergency"
        # Emergency blasts primary ceiling ON too!
        assert hass.states.get("light.kitchen_ceiling").state == "on"
        assert hass.states.get("light.dining_table_lamp").state == "on"
        assert hass.states.get("light.dining_wall_bar").state == "on"

        await hass.services.async_call(
            "switch",
            "turn_off",
            {"entity_id": "switch.lumina_home_emergency_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("sensor.lumina_home_home_status").state == "night"

        await hass.services.async_call(
            "switch",
            "turn_off",
            {"entity_id": "switch.lumina_home_night_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("sensor.lumina_home_home_status").state == "normal"

        # Test Central Hub Faker Mode switch & domain service (time-agnostic assertions)
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.lumina_home_faker_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        hub_status_faker = hass.states.get("sensor.lumina_home_home_status")
        assert hub_status_faker is not None and hub_status_faker.state == "faker", (
            hub_status_faker
        )
        assert hub_status_faker.attributes.get("faker_mode") is True
        assert hub_status_faker.attributes.get("faker_phase") is not None

        await hass.services.async_call(
            DOMAIN, "set_faker_mode", {"enabled": False}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.get("sensor.lumina_home_home_status").state == "normal"

        # Verify Night Lock protects room from whole-home Night Mode exit
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.kitchen_dining_room_lumina_night_lock"},
            blocking=True,
        )
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.lumina_home_night_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("select.kitchen_dining_room_lumina_mood").state == "night"

        await hass.services.async_call(
            "switch",
            "turn_off",
            {"entity_id": "switch.lumina_home_night_mode"},
            blocking=True,
        )
        await hass.async_block_till_done()
        # Room stays in `night` because Night Lock is enabled!
        assert hass.states.get("select.kitchen_dining_room_lumina_mood").state == "night"

        # Direct room select wakes it back to `auto`
        await hass.services.async_call(
            "select",
            "select_option",
            {
                "entity_id": "select.kitchen_dining_room_lumina_mood",
                "option": "auto",
            },
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("select.kitchen_dining_room_lumina_mood").state == "auto"

        # Turn Night Lock back OFF before Phase 2 cold restart
        await hass.services.async_call(
            "switch",
            "turn_off",
            {"entity_id": "switch.kitchen_dining_room_lumina_night_lock"},
            blocking=True,
        )
        await hass.async_block_till_done()

        # 7. Clean unload & shutdown
        print("  [7/7] Unloading config entries and shutting down Home Assistant Core...")
        assert await hass.config_entries.async_unload(hub_entry.entry_id)
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

    finally:
        await hass.async_stop()
        root_logger.removeHandler(capture)

    _assert_clean_logs(capture)
    total_elapsed = time.monotonic() - t0
    print(f"  Phase 1 PASS in {total_elapsed:.2f}s")


async def run_cold_restart_test(config_dir: Path) -> None:
    """Boot a fresh HA Core process against persisted .storage (upgrade/restart path)."""
    capture = LogCaptureHandler()
    capture.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    root_logger = logging.getLogger()
    root_logger.addHandler(capture)

    t0 = time.monotonic()
    runtime_cfg = RuntimeConfig(
        config_dir=str(config_dir),
        skip_pip=True,
        skip_pip_packages=set(),
        recovery_mode=False,
        verbose=False,
        log_rotate_days=None,
        log_file=None,
        log_no_color=True,
        debug=False,
        open_ui=False,
        safe_mode=False,
    )

    print("  [8/8] Cold-restarting fresh HA Core process with persisted lumina_mood entry...")
    hass: HomeAssistant | None = await bootstrap.async_setup_hass(runtime_cfg)
    if hass is None:
        raise AssertionError("Cold restart bootstrap.async_setup_hass returned None")
    try:
        await hass.async_start()
        await hass.async_block_till_done()
        entries = hass.config_entries.async_entries(DOMAIN)
        assert len(entries) == 2, f"Expected 2 persisted entries (Room + Hub), found {len(entries)}"
        for persisted in entries:
            assert persisted.state is ConfigEntryState.LOADED, (
                f"Persisted entry '{persisted.title}' failed to load on cold restart: {persisted.state}"
            )
        managed_lights = hass.states.get("sensor.kitchen_dining_room_lumina_managed_lights")
        hub_rooms = hass.states.get("sensor.lumina_home_controlled_rooms")
        assert (
            managed_lights is not None
            and "kitchen_ceiling [P:" in managed_lights.state
        ), f"Unexpected Managed Lights state on cold restart: {managed_lights}"
        assert (
            hub_rooms is not None
            and "Kitchen & Dining Room" in hub_rooms.state
        ), f"Unexpected Hub Controlled Rooms on cold restart: {hub_rooms}"
        print(
            f"        Cold restart loaded cleanly in {time.monotonic() - t0:.2f}s "
            f"(Managed Lights: {managed_lights.state} | Hub: {hub_rooms.state})"
        )
    finally:
        await hass.async_stop()
        root_logger.removeHandler(capture)

    _assert_clean_logs(capture)


def _assert_clean_logs(capture: LogCaptureHandler) -> None:
    """Fail if any ERROR, lumina_mood warning/deprecation, or blocking call occurred."""
    lumina_errors = [
        e for e in capture.errors if "lumina_mood" in e or "Traceback" in e
    ]
    if lumina_errors or capture.lumina_warnings or capture.blocking_warnings:
        print("\nCaptured issues during live HA Core run:", file=sys.stderr)
        for line in lumina_errors + capture.lumina_warnings + capture.blocking_warnings:
            print(f"  ! {line}", file=sys.stderr)
        raise AssertionError(
            "Home Assistant logged errors or blocking warnings during test"
        )

    if capture.errors:
        print(
            "\nNon-lumina HA errors observed (failing strict startup check):",
            file=sys.stderr,
        )
        for line in capture.errors:
            print(f"  ! {line}", file=sys.stderr)
        raise AssertionError("Home Assistant logged startup errors")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Lumina Mood inside real HA Core.")
    parser.add_argument("--config", required=True, type=Path, help="Temp HA config dir")
    parser.add_argument(
        "--phase",
        choices=("setup", "cold-restart"),
        default="setup",
        help="Test phase to run",
    )
    args = parser.parse_args()

    try:
        if args.phase == "setup":
            asyncio.run(run_integration_test(args.config))
        else:
            asyncio.run(run_cold_restart_test(args.config))
            print("\nPASS: Pristine Home Assistant Core integration & cold-restart tests succeeded!")
    except Exception as exc:  # noqa: BLE001
        print(f"\nFAIL: {exc}", file=sys.stderr)
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
