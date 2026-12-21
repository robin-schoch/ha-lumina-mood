"""RoomController orchestrating occupancy, weather-immune daylight, moods, and overrides."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.const import STATE_OFF as HA_STATE_OFF
from homeassistant.const import STATE_ON as HA_STATE_ON
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ACCENT_LIGHTS,
    CONF_AUTO_DISCOVER,
    CONF_DOOR_SENSORS,
    CONF_EXCLUDED_LIGHTS,
    CONF_ILLUMINANCE_SENSORS,
    CONF_MEDIA_PLAYERS,
    CONF_NAME,
    CONF_OCCUPANCY_SENSORS,
    CONF_PRIMARY_LIGHTS,
    CONF_SECONDARY_LIGHTS,
    CONF_TV_OFF_LIGHTS,
    CONF_WEATHER_ENTITY,
    DEFAULT_BRIGHT_THRESHOLD_LUX,
    DEFAULT_CIRCADIAN_TICK_SECONDS,
    DEFAULT_COOLDOWN_SECONDS,
    DEFAULT_DARK_THRESHOLD_LUX,
    DEFAULT_HARVEST_BRIGHTNESS_DEADBAND,
    DEFAULT_HARVEST_MIN_INTERVAL_SECONDS,
    DEFAULT_HARVEST_TRANSITION_SECONDS,
    DEFAULT_MIN_ON_DWELL_MINUTES,
    DEFAULT_OCCUPANCY_HOLD_SECONDS,
    DEFAULT_SELF_ILLUM_MEASURE_DELAY_SECONDS,
    DEFAULT_SNOOZE_MINUTES,
    EVENT_STATE_CHANGED,
    MOOD_AUTO,
    MOOD_MOVIE,
    MOOD_NIGHT,
    MOODS_LIST,
    STATE_COOLDOWN,
    STATE_EMERGENCY,
    STATE_FAKER,
    STATE_MANUAL_OVERRIDE,
    STATE_OFF,
    STATE_ON,
    STATE_SNOOZED,
    STATE_SUPPRESSED_DAYLIGHT,
    STORAGE_KEY_PREFIX,
    STORAGE_VERSION,
    SUN_ENTITY_ID,
    TV_ON_STATES,
)
from .daylight import DaylightConfig, DaylightEngine, DaylightSnapshot
from .discovery import (
    AreaDevices,
    discover_areas_devices,
    discover_best_weather_entity,
    normalize_area_ids,
)
from .light_engine import LightArbitrator, LightEngine, is_onoff_only_light
from .moods import EMERGENCY_PROFILE, MoodProfile, resolve_mood_profile

_LOGGER = logging.getLogger(__name__)

_AUDIO_CONTENT_TYPES: frozenset[str] = frozenset(
    {"music", "podcast", "playlist", "track"}
)
_AUDIO_APP_KEYWORDS: tuple[str, ...] = (
    "spotify",
    "apple music",
    "music",
    "podcast",
    "tidal",
    "deezer",
    "soundcloud",
    "radio",
    "tunein",
    "sonos",
    "airplay",
    "bluetooth",
    "phono",
    "tuner",
)
_IDLE_HOME_APPS: frozenset[str] = frozenset(
    {
        "",
        "none",
        "home",
        "headboard",
        "launcher",
        "backdrop",
        "ambient",
        "screensaver",
        "screen saver",
        "dream",
        "settings",
        "einstellungen",
    }
)

ListenerCallback = Callable[[], None]


class RoomController:
    """Zero-click adaptive lighting controller for a single room / HA Area."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        arbitrator: LightArbitrator,
    ) -> None:
        """Initialize the room controller."""
        self.hass = hass
        self.entry = entry
        self._arbitrator = arbitrator
        self._light_engine = LightEngine(hass, entry.entry_id, arbitrator)
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{STORAGE_KEY_PREFIX}_{entry.entry_id}"
        )

        # Config (supports single or multiple Areas for open-plan spaces)
        merged_cfg = {**entry.data, **entry.options}
        self.area_ids: tuple[str, ...] = normalize_area_ids(merged_cfg)
        self.room_name: str = entry.data.get(CONF_NAME) or entry.title or "Room"
        self.devices = AreaDevices((), (), (), (), (), (), None)

        # User-configurable runtime settings (all active by default for zero-click UX!)
        self._automation_enabled: bool = True
        self._daylight_control_enabled: bool = True
        self._daylight_harvesting_enabled: bool = True
        self._auto_movie_enabled: bool = True
        self._door_entry_enabled: bool = True
        self._night_lock_enabled: bool = False
        self._occupancy_hold_seconds: float = float(DEFAULT_OCCUPANCY_HOLD_SECONDS)
        self._cooldown_seconds: float = float(DEFAULT_COOLDOWN_SECONDS)
        self._dark_threshold_lux: float = DEFAULT_DARK_THRESHOLD_LUX
        self._bright_threshold_lux: float = DEFAULT_BRIGHT_THRESHOLD_LUX
        self._min_on_dwell_minutes: float = float(DEFAULT_MIN_ON_DWELL_MINUTES)

        # Mood state
        self._mood: str = MOOD_AUTO
        self._previous_mood: str = MOOD_AUTO
        self._pre_movie_mood: str | None = None
        self._auto_movie_active: bool = False
        self._tv_on: bool = False

        # Occupancy & lighting state machine
        self._room_state: str = STATE_OFF
        self._sensor_occupied: bool = False
        self._manual_override: bool = False
        self._manual_override_off: bool = False
        self._snooze_until: datetime | None = None
        self._emergency_active: bool = False
        self._faker_active: bool = False
        self._faker_lit: bool = False
        self._faker_mood: str | None = None

        # Daylight & harvesting state
        self._daylight = DaylightEngine(self._build_daylight_config())
        self._last_applied_brightness_pct: int | None = None
        self._last_applied_effective_brightness: float = 0.0
        self._last_harvest_apply_ts: float = 0.0
        self._last_applied_kelvin: int | None = None
        self._pending_calibration_before: tuple[float, float] | None = None

        # Subscriptions / timers (core listeners kept separate from device listeners)
        self._core_unsubs: list[CALLBACK_TYPE] = []
        self._device_unsubs: list[CALLBACK_TYPE] = []
        self._registry_refresh_timer: CALLBACK_TYPE | None = None
        self._hold_timer: CALLBACK_TYPE | None = None
        self._cooldown_timer: CALLBACK_TYPE | None = None
        self._snooze_timer: CALLBACK_TYPE | None = None
        self._calibration_timer: CALLBACK_TYPE | None = None
        self._listeners: set[ListenerCallback] = set()
        self._listeners_active: bool = False

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def entry_id(self) -> str:
        """Return config entry ID."""
        return self.entry.entry_id

    @property
    def area_id(self) -> str | None:
        """Return primary area ID (or None if unassociated)."""
        return self.area_ids[0] if self.area_ids else None

    @property
    def automation_enabled(self) -> bool:
        """Return True if room automation is enabled."""
        return self._automation_enabled

    @property
    def daylight_control_enabled(self) -> bool:
        """Return True if daylight suppression is enabled."""
        return self._daylight_control_enabled

    @property
    def daylight_harvesting_enabled(self) -> bool:
        """Return True if smooth daylight harvesting is enabled."""
        return self._daylight_harvesting_enabled

    @property
    def auto_movie_enabled(self) -> bool:
        """Return True if TV playback automatically activates Movie mood."""
        return self._auto_movie_enabled

    @property
    def is_tv_on(self) -> bool:
        """Return True if any room TV / video display entity is currently on."""
        return self._tv_on

    @property
    def door_entry_enabled(self) -> bool:
        """Return True if opening a room door sensor triggers lights on entry."""
        return self._door_entry_enabled

    @property
    def night_lock_enabled(self) -> bool:
        """Return True if Night Lock protects this room from whole-home exits."""
        return self._night_lock_enabled or self.devices.area_night_lock

    @property
    def is_night_locked(self) -> bool:
        """Return True when Night Lock is enabled and this room is currently in Night mood."""
        return self.night_lock_enabled and self._mood == MOOD_NIGHT

    @property
    def occupancy_hold_seconds(self) -> float:
        """Seconds to keep full brightness after occupancy clears."""
        return self._occupancy_hold_seconds

    @property
    def cooldown_seconds(self) -> float:
        """Seconds to dim lights before turning off."""
        return self._cooldown_seconds

    @property
    def dark_threshold_lux(self) -> float:
        """Natural lux threshold below which lights turn on."""
        return self._dark_threshold_lux

    @property
    def bright_threshold_lux(self) -> float:
        """Natural lux threshold above which daylight suppresses lights."""
        return self._bright_threshold_lux

    @property
    def min_on_dwell_minutes(self) -> float:
        """Minimum minutes lights stay on during variable weather."""
        return self._min_on_dwell_minutes

    @property
    def mood(self) -> str:
        """Return active mood name."""
        return self._mood

    @property
    def previous_mood(self) -> str:
        """Return previous mood name."""
        return self._previous_mood

    @property
    def available_moods(self) -> list[str]:
        """Return all selectable moods."""
        return list(MOODS_LIST)

    @property
    def room_state(self) -> str:
        """Return current room lighting state."""
        return self._room_state

    @property
    def is_occupied(self) -> bool:
        """Return True if occupancy/motion is currently detected."""
        return self._sensor_occupied

    @property
    def is_cooldown(self) -> bool:
        """Return True if room is in dimmed cooldown warning phase."""
        return self._room_state == STATE_COOLDOWN

    @property
    def is_lights_active(self) -> bool:
        """Return True if room lights are currently commanded ON, cooldown, emergency, or faker."""
        return self._room_state in (
            STATE_ON,
            STATE_COOLDOWN,
            STATE_EMERGENCY,
            STATE_FAKER,
        )

    @property
    def is_emergency(self) -> bool:
        """Return True if whole-home Emergency Mode is active on this room."""
        return self._emergency_active

    @property
    def is_faker_active(self) -> bool:
        """Return True while whole-home Faker Mode controls this room."""
        return self._faker_active

    @property
    def is_faker_lit(self) -> bool:
        """Return True while Faker Mode has simulated lights ON in this room."""
        return self._faker_active and self._faker_lit

    @property
    def faker_mood(self) -> str | None:
        """Return the active simulated Faker mood, if lit."""
        return self._faker_mood if self._faker_active else None

    @property
    def is_faker_excluded_by_area(self) -> bool:
        """Return True if any managed Area carries a `lumina_no_faker` / `virtual` label."""
        return self.devices.area_no_faker

    @property
    def is_manual_override(self) -> bool:
        """Return True if human manual adjustment is currently respected."""
        return self._manual_override

    @property
    def is_snoozed(self) -> bool:
        """Return True if lights are temporarily snoozed/blocked."""
        if self._snooze_until is None:
            return False
        return datetime.now(UTC) < self._snooze_until

    @property
    def daylight_snapshot(self) -> DaylightSnapshot:
        """Return latest weather-immune daylight snapshot."""
        return self._daylight.snapshot

    @property
    def current_profile(self) -> MoodProfile:
        """Resolve the current effective MoodProfile."""
        local_now = dt_util.now()
        local_hour = local_now.hour + local_now.minute / 60.0
        return resolve_mood_profile(
            self._mood,
            sun_elevation=self._read_sun_elevation(),
            local_hour=local_hour,
        )

    @property
    def diagnostic_attributes(self) -> dict[str, Any]:
        """Return rich diagnostic attributes for HA dashboard & debugging."""
        snap = self._daylight.snapshot
        profile = self.current_profile
        primary_kelvin = (
            profile.primary.color_temp_kelvin if profile.primary else None
        )
        return {
            "room_state": self._room_state,
            "mood": self._mood,
            "resolved_profile": profile.name,
            "previous_mood": self._previous_mood,
            "circadian_kelvin": primary_kelvin,
            "occupied": self._sensor_occupied,
            "automation_enabled": self._automation_enabled,
            "daylight_control_enabled": self._daylight_control_enabled,
            "daylight_harvesting_enabled": self._daylight_harvesting_enabled,
            "daylight_sufficient": snap.sufficient,
            "daylight_factor_pct": round(snap.daylight_factor * 100.0, 1),
            "harvesting_scale": snap.harvesting_scale,
            "effective_brightness_pct": round(
                self._last_applied_effective_brightness * 100.0, 1
            ),
            "raw_lux": snap.raw_lux,
            "natural_lux": snap.natural_lux,
            "smoothed_natural_lux": snap.smoothed_natural_lux,
            "estimated_light_lux": snap.estimated_light_lux,
            "calibration_samples": self._daylight.calibration_samples,
            "active_dark_threshold_lux": snap.active_dark_threshold,
            "active_bright_threshold_lux": snap.active_bright_threshold,
            "solar_factor": snap.solar_factor,
            "weather_factor": snap.weather_factor,
            "weather_variability": snap.variability,
            "pending_daylight_target": snap.pending_target,
            "pending_remaining_seconds": snap.pending_remaining_s,
            "dwell_remaining_seconds": snap.dwell_remaining_s,
            "manual_override": self._manual_override,
            "emergency_active": self._emergency_active,
            "faker_active": self._faker_active,
            "faker_lit": self.is_faker_lit,
            "faker_mood": self.faker_mood,
            "area_no_faker": self.devices.area_no_faker,
            "snoozed": self.is_snoozed,
            "snooze_until": (
                None if self._snooze_until is None else self._snooze_until.isoformat()
            ),
            "auto_movie_active": self._auto_movie_active,
            "tv_on": self._tv_on,
            "tv_off_lights": list(self.devices.tv_off_lights),
            "door_entry_enabled": self._door_entry_enabled,
            "night_lock_enabled": self.night_lock_enabled,
            "night_locked": self.is_night_locked,
            "area_night_lock": self.devices.area_night_lock,
            "area_ids": list(self.area_ids),
            "occupancy_sensors": list(self.devices.occupancy_sensors),
            "suppressed_occupancy_sensors": list(
                self.devices.suppressed_occupancy_sensors
            ),
            "door_sensors": list(self.devices.door_sensors),
            "illuminance_sensors": list(self.devices.illuminance_sensors),
            "primary_lights": list(self.devices.primary_lights),
            "secondary_lights": list(self.devices.secondary_lights),
            "accent_lights": list(self.devices.accent_lights),
            "no_night_lights": list(self.devices.no_night_lights),
            "only_moods_by_light": {
                k: list(v) for k, v in self.devices.only_moods_by_light.items()
            },
            "blocked_moods_by_light": {
                k: list(v) for k, v in self.devices.blocked_moods_by_light.items()
            },
            "excluded_lights": list(self.devices.excluded_lights),
            "light_classification": dict(self.devices.light_reasons),
            "media_players": list(self.devices.media_players),
            "weather_entity": self.devices.weather_entity,
        }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def add_listener(self, listener: ListenerCallback) -> CALLBACK_TYPE:
        """Subscribe an entity callback to controller state changes."""
        self._listeners.add(listener)

        @callback
        def _remove() -> None:
            self._listeners.discard(listener)

        return _remove

    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            listener()

    async def async_start(self, *, attach_listeners: bool = True) -> None:
        """Load persisted calibration, discover area devices, and optionally attach listeners."""
        saved = await self._store.async_load()
        if isinstance(saved, dict):
            saved_lux = saved.get("estimated_light_lux")
            if isinstance(saved_lux, (int, float)) and saved_lux > 0:
                self._daylight = DaylightEngine(
                    self._build_daylight_config(),
                    initial_estimated_light_lux=float(saved_lux),
                )

        self._refresh_devices()
        # Bootstrap initial sensor readings cleanly
        self._sensor_occupied = self._compute_any_occupancy_on()
        self._tv_on = self._compute_any_tv_on()
        self._evaluate_daylight(force_immediate=True)
        if attach_listeners:
            self.async_activate_listeners()
        else:
            self._notify_listeners()

    def async_activate_listeners(self) -> None:
        """Attach live device & core listeners after entity state restoration finishes."""
        if self._listeners_active:
            return
        self._listeners_active = True
        # Re-read readings after restored thresholds/dwell/mood are loaded
        self._sensor_occupied = self._compute_any_occupancy_on()
        self._tv_on = self._compute_any_tv_on()
        self._evaluate_daylight(force_immediate=True)
        self._attach_device_listeners()
        self._attach_core_listeners()
        self._notify_listeners()

    async def async_stop(self) -> None:
        """Detach all listeners, cancel timers, and release arbitrator claims."""
        self._listeners_active = False
        self._clear_all_timers()
        self._detach_device_listeners()
        self._detach_core_listeners()
        self._arbitrator.release_all_for_owner(self.entry_id)

    def _refresh_devices(self) -> None:
        """Merge zero-click multi-Area discovery with any optional user overrides."""
        opts = {**self.entry.data, **self.entry.options}
        self.area_ids = normalize_area_ids(opts)
        excluded = set(opts.get(CONF_EXCLUDED_LIGHTS) or ())
        auto_discover = opts.get(CONF_AUTO_DISCOVER, True)

        discovered = (
            discover_areas_devices(
                self.hass, self.area_ids, excluded_lights=excluded
            )
            if auto_discover
            else AreaDevices(
                (), (), (), (), (), (), discover_best_weather_entity(self.hass)
            )
        )

        def _pick_list(key: str, fallback: tuple[str, ...]) -> tuple[str, ...]:
            override = opts.get(key)
            if override is not None and len(override) > 0:
                return tuple(eid for eid in override if eid not in excluded)
            return fallback

        weather_override = opts.get(CONF_WEATHER_ENTITY)
        weather_entity = (
            weather_override
            if isinstance(weather_override, str) and weather_override
            else discovered.weather_entity
        )

        primary = _pick_list(CONF_PRIMARY_LIGHTS, discovered.primary_lights)
        secondary = _pick_list(CONF_SECONDARY_LIGHTS, discovered.secondary_lights)
        accent = _pick_list(CONF_ACCENT_LIGHTS, discovered.accent_lights)

        reasons: dict[str, str] = {}
        for role_name, group, key in (
            ("primary", primary, CONF_PRIMARY_LIGHTS),
            ("secondary", secondary, CONF_SECONDARY_LIGHTS),
            ("accent", accent, CONF_ACCENT_LIGHTS),
        ):
            is_override = bool(opts.get(key))
            for eid in group:
                if is_override:
                    reasons[eid] = f"{role_name} (options_override)"
                else:
                    reasons[eid] = discovered.light_reasons.get(
                        eid, f"{role_name} (auto)"
                    )

        raw_tv_off = set(discovered.tv_off_lights) | set(
            opts.get(CONF_TV_OFF_LIGHTS) or ()
        )
        tv_off_lights = tuple(sorted(lid for lid in raw_tv_off if lid not in excluded))
        for eid in tv_off_lights:
            if eid in reasons and "no-tv" not in reasons[eid]:
                if reasons[eid].endswith(")"):
                    reasons[eid] = f"{reasons[eid][:-1]}, no-tv)"
                else:
                    reasons[eid] = f"{reasons[eid]} (no-tv)"

        self.devices = AreaDevices(
            occupancy_sensors=_pick_list(
                CONF_OCCUPANCY_SENSORS, discovered.occupancy_sensors
            ),
            illuminance_sensors=_pick_list(
                CONF_ILLUMINANCE_SENSORS, discovered.illuminance_sensors
            ),
            primary_lights=primary,
            secondary_lights=secondary,
            accent_lights=accent,
            media_players=_pick_list(CONF_MEDIA_PLAYERS, discovered.media_players),
            weather_entity=weather_entity,
            door_sensors=_pick_list(CONF_DOOR_SENSORS, discovered.door_sensors),
            excluded_lights=discovered.excluded_lights,
            no_night_lights=discovered.no_night_lights,
            tv_off_lights=tv_off_lights,
            only_moods_by_light=discovered.only_moods_by_light,
            blocked_moods_by_light=discovered.blocked_moods_by_light,
            suppressed_occupancy_sensors=discovered.suppressed_occupancy_sensors,
            light_reasons=reasons,
            area_night_lock=discovered.area_night_lock,
            area_no_faker=discovered.area_no_faker,
        )

    def _attach_device_listeners(self) -> None:
        """Attach state-change listeners for currently discovered room devices."""
        self._detach_device_listeners()

        if self.devices.occupancy_sensors:
            self._device_unsubs.append(
                async_track_state_change_event(
                    self.hass,
                    list(self.devices.occupancy_sensors),
                    self._async_on_occupancy_event,
                )
            )

        if self.devices.door_sensors:
            self._device_unsubs.append(
                async_track_state_change_event(
                    self.hass,
                    list(self.devices.door_sensors),
                    self._async_on_door_event,
                )
            )

        if self.devices.illuminance_sensors:
            self._device_unsubs.append(
                async_track_state_change_event(
                    self.hass,
                    list(self.devices.illuminance_sensors),
                    self._async_on_illuminance_event,
                )
            )

        daylight_context_entities: list[str] = [SUN_ENTITY_ID]
        if self.devices.weather_entity:
            daylight_context_entities.append(self.devices.weather_entity)
        self._device_unsubs.append(
            async_track_state_change_event(
                self.hass,
                daylight_context_entities,
                self._async_on_daylight_context_event,
            )
        )

        if self.devices.all_lights:
            self._device_unsubs.append(
                async_track_state_change_event(
                    self.hass,
                    list(self.devices.all_lights),
                    self._async_on_managed_light_event,
                )
            )

        if self.devices.media_players:
            self._device_unsubs.append(
                async_track_state_change_event(
                    self.hass,
                    list(self.devices.media_players),
                    self._async_on_media_player_event,
                )
            )

    def _attach_core_listeners(self) -> None:
        """Attach persistent periodic tick and post-boot debounced registry listeners."""
        self._detach_core_listeners()

        # Periodic 60s tick for smooth circadian shift, pending daylight timers & harvesting
        self._core_unsubs.append(
            async_track_time_interval(
                self.hass,
                self._async_periodic_tick,
                timedelta(seconds=DEFAULT_CIRCADIAN_TICK_SECONDS),
            )
        )

        # NEVER listen to registry events during Home Assistant boot!
        # Wait until HA finishes starting so boot entity registration storms
        # (Zigbee2MQTT, Matter, ESPHome, our own platforms) cannot starve MainThread.
        if self.area_ids:
            if getattr(self.hass, "is_running", True):
                self._attach_registry_listeners()
            else:
                self._core_unsubs.append(
                    self.hass.bus.async_listen_once(
                        EVENT_HOMEASSISTANT_STARTED,
                        self._async_on_ha_started,
                    )
                )

    def _attach_registry_listeners(self) -> None:
        """Listen for post-boot Area/Label changes (filtered + debounced)."""
        self._core_unsubs.append(
            self.hass.bus.async_listen(
                er.EVENT_ENTITY_REGISTRY_UPDATED,
                self._async_on_entity_registry_updated,
            )
        )
        self._core_unsubs.append(
            self.hass.bus.async_listen(
                dr.EVENT_DEVICE_REGISTRY_UPDATED,
                self._async_on_device_registry_updated,
            )
        )
        label_event = getattr(lr, "EVENT_LABEL_REGISTRY_UPDATED", None)
        if label_event:
            self._core_unsubs.append(
                self.hass.bus.async_listen(
                    label_event,
                    self._async_on_label_registry_updated,
                )
            )
        area_event = getattr(ar, "EVENT_AREA_REGISTRY_UPDATED", None)
        if area_event:
            self._core_unsubs.append(
                self.hass.bus.async_listen(
                    area_event,
                    self._async_on_area_registry_updated,
                )
            )

    @callback
    def _async_on_ha_started(self, _event: Event) -> None:
        """Run one clean post-boot discovery refresh and enable debounced sync."""
        self._attach_registry_listeners()
        self._schedule_registry_refresh(delay=2.0)

    def _detach_device_listeners(self) -> None:
        while self._device_unsubs:
            unsub = self._device_unsubs.pop()
            unsub()

    def _detach_core_listeners(self) -> None:
        while self._core_unsubs:
            unsub = self._core_unsubs.pop()
            unsub()

    def _clear_all_timers(self) -> None:
        for attr in (
            "_registry_refresh_timer",
            "_hold_timer",
            "_cooldown_timer",
            "_snooze_timer",
            "_calibration_timer",
        ):
            timer = getattr(self, attr)
            if timer is not None:
                timer()
                setattr(self, attr, None)

    def _clear_hold_timer(self) -> None:
        if self._hold_timer is not None:
            self._hold_timer()
            self._hold_timer = None

    def _clear_cooldown_timer(self) -> None:
        if self._cooldown_timer is not None:
            self._cooldown_timer()
            self._cooldown_timer = None

    # ------------------------------------------------------------------
    # Silent State Restoration (used in entity async_added_to_hass)
    # ------------------------------------------------------------------

    def restore_automation_enabled(self, enabled: bool) -> None:
        """Restore persisted automation toggle silently without triggering side effects."""
        self._automation_enabled = enabled

    def restore_daylight_control_enabled(self, enabled: bool) -> None:
        """Restore persisted daylight control toggle silently."""
        self._daylight_control_enabled = enabled

    def restore_daylight_harvesting_enabled(self, enabled: bool) -> None:
        """Restore persisted daylight harvesting toggle silently."""
        self._daylight_harvesting_enabled = enabled
        self._daylight.update_config(self._build_daylight_config())

    def restore_auto_movie_enabled(self, enabled: bool) -> None:
        """Restore persisted auto-movie toggle silently."""
        self._auto_movie_enabled = enabled

    def restore_door_entry_enabled(self, enabled: bool) -> None:
        """Restore persisted door entry trigger toggle silently."""
        self._door_entry_enabled = enabled

    def restore_night_lock_enabled(self, enabled: bool) -> None:
        """Restore persisted night lock toggle silently."""
        self._night_lock_enabled = enabled

    def restore_occupancy_hold_seconds(self, seconds: float) -> None:
        """Restore persisted occupancy hold silently."""
        self._occupancy_hold_seconds = max(0.0, float(seconds))

    def restore_cooldown_seconds(self, seconds: float) -> None:
        """Restore persisted cooldown duration silently."""
        self._cooldown_seconds = max(0.0, float(seconds))

    def restore_dark_threshold_lux(self, lux: float) -> None:
        """Restore persisted dark threshold silently."""
        self._dark_threshold_lux = max(0.0, float(lux))
        self._daylight.update_config(self._build_daylight_config())

    def restore_bright_threshold_lux(self, lux: float) -> None:
        """Restore persisted bright threshold silently."""
        self._bright_threshold_lux = max(self._dark_threshold_lux + 20.0, float(lux))
        self._daylight.update_config(self._build_daylight_config())

    def restore_min_on_dwell_minutes(self, minutes: float) -> None:
        """Restore persisted min on dwell silently."""
        self._min_on_dwell_minutes = max(0.0, float(minutes))
        self._daylight.update_config(self._build_daylight_config())

    def restore_mood(self, mood: str) -> None:
        """Restore persisted mood silently."""
        if mood in MOODS_LIST:
            self._mood = mood
            self._previous_mood = mood

    # ------------------------------------------------------------------
    # Public Controls (Entities & Services)
    # ------------------------------------------------------------------

    async def async_set_automation_enabled(self, enabled: bool) -> None:
        """Enable or disable automatic room lighting."""
        self._automation_enabled = enabled
        if not enabled:
            self._clear_hold_timer()
            self._clear_cooldown_timer()
        else:
            await self._async_reconcile(reason="automation_enabled")
        self._notify_listeners()

    async def async_set_daylight_control_enabled(self, enabled: bool) -> None:
        """Enable or disable daylight suppression."""
        self._daylight_control_enabled = enabled
        await self._async_reconcile(reason="daylight_toggle")
        self._notify_listeners()

    async def async_set_daylight_harvesting_enabled(self, enabled: bool) -> None:
        """Enable or disable continuous daylight brightness harvesting."""
        self._daylight_harvesting_enabled = enabled
        self._daylight.update_config(self._build_daylight_config())
        self._evaluate_daylight(force_immediate=False)
        if self.is_lights_active and not self._manual_override and not self._faker_active:
            await self._async_apply_current_lighting(force_apply=True)
        self._notify_listeners()

    async def async_set_auto_movie_enabled(self, enabled: bool) -> None:
        """Enable or disable automatic TV movie mood."""
        self._auto_movie_enabled = enabled
        if not enabled and self._auto_movie_active:
            self._auto_movie_active = False
            restore = self._pre_movie_mood
            self._pre_movie_mood = None
            if restore and self._mood == MOOD_MOVIE:
                await self.async_set_mood(restore)
        self._notify_listeners()

    async def async_set_door_entry_enabled(self, enabled: bool) -> None:
        """Enable or disable instant lighting on door open (entry-only trigger)."""
        self._door_entry_enabled = enabled
        self._notify_listeners()

    async def async_set_night_lock_enabled(self, enabled: bool) -> None:
        """Enable or disable Night Lock protection for this room."""
        self._night_lock_enabled = enabled
        if not enabled and self.devices.area_night_lock:
            _LOGGER.debug(
                "%s: Night Lock switch turned off, but Area still carries a "
                "lumina_night_lock label so Night Lock remains active",
                self.room_name,
            )
        self._notify_listeners()

    def set_occupancy_hold_seconds(self, seconds: float) -> None:
        """Update occupancy hold duration."""
        self._occupancy_hold_seconds = max(0.0, float(seconds))
        self._notify_listeners()

    def set_cooldown_seconds(self, seconds: float) -> None:
        """Update cooldown dimming duration."""
        self._cooldown_seconds = max(0.0, float(seconds))
        self._notify_listeners()

    async def async_set_dark_threshold_lux(self, lux: float) -> None:
        """Update natural dark threshold."""
        self._dark_threshold_lux = max(0.0, float(lux))
        self._daylight.update_config(self._build_daylight_config())
        self._evaluate_daylight(force_immediate=True)
        await self._async_reconcile(reason="threshold_updated")
        self._notify_listeners()

    async def async_set_bright_threshold_lux(self, lux: float) -> None:
        """Update natural bright threshold."""
        self._bright_threshold_lux = max(self._dark_threshold_lux + 20.0, float(lux))
        self._daylight.update_config(self._build_daylight_config())
        self._evaluate_daylight(force_immediate=True)
        await self._async_reconcile(reason="threshold_updated")
        self._notify_listeners()

    async def async_set_min_on_dwell_minutes(self, minutes: float) -> None:
        """Update minimum on-dwell minutes."""
        self._min_on_dwell_minutes = max(0.0, float(minutes))
        self._daylight.update_config(self._build_daylight_config())
        self._evaluate_daylight(force_immediate=False)
        self._notify_listeners()

    async def async_set_mood(self, mood: str) -> None:
        """Switch to a named mood (clears manual override so user intent takes effect)."""
        if mood not in MOODS_LIST:
            _LOGGER.warning("Ignoring unknown mood '%s'", mood)
            return
        prev_mood = self._mood
        prev_allow_daylight = self.current_profile.allow_daylight_suppression
        if mood == MOOD_NIGHT:
            self._auto_movie_active = False
            self._pre_movie_mood = None
        if mood != self._mood:
            self._previous_mood = self._mood
            self._mood = mood
        self._manual_override = False
        self._manual_override_off = False
        if not self._emergency_active and not self._faker_active:
            if self.is_lights_active:
                should_check_daylight = (
                    mood == MOOD_AUTO
                    or prev_mood == MOOD_NIGHT
                    or not prev_allow_daylight
                )
                if should_check_daylight and self._should_suppress_for_daylight():
                    await self._async_turn_off_room(
                        force=False, target_state=STATE_SUPPRESSED_DAYLIGHT
                    )
                else:
                    await self._async_apply_current_lighting(
                        reroll_gradients=True, force_apply=True
                    )
            elif (
                self._room_state == STATE_SUPPRESSED_DAYLIGHT
                and self._automation_enabled
                and self._sensor_occupied
                and not self.is_snoozed
                and not self._should_suppress_for_daylight()
            ):
                await self._async_activate_on(bypass_daylight=False)
        self._notify_listeners()

    async def async_previous_mood(self) -> None:
        """Revert to the previous mood."""
        await self.async_set_mood(self._previous_mood)

    async def async_manual_turn_on(self) -> None:
        """Explicitly turn on room lights via Lumina switch/button."""
        self._clear_snooze_internal()
        self._manual_override = False
        self._manual_override_off = False
        self._clear_hold_timer()
        self._clear_cooldown_timer()
        await self._async_activate_on(bypass_daylight=True)
        if not self._sensor_occupied:
            # Keep manually turned-on lights on for a generous hold window if unoccupied
            hold = max(self._occupancy_hold_seconds, 120.0)
            self._start_hold_timer(hold)
        self._notify_listeners()

    async def async_manual_turn_off(self) -> None:
        """Explicitly turn off room lights via Lumina switch/button."""
        self._clear_hold_timer()
        self._clear_cooldown_timer()
        await self._async_turn_off_room(force=True, target_state=STATE_OFF)
        if self._sensor_occupied:
            # Respect user turning lights off while still in the room!
            self._manual_override = True
            self._manual_override_off = True
            self._room_state = STATE_MANUAL_OVERRIDE
        self._notify_listeners()

    async def async_toggle_lights(self) -> None:
        """Toggle room lights on/off."""
        if self.is_lights_active:
            await self.async_manual_turn_off()
        else:
            await self.async_manual_turn_on()

    async def async_snooze(self, minutes: float = DEFAULT_SNOOZE_MINUTES) -> None:
        """Block automatic lighting and turn off room lights for `minutes`."""
        seconds = max(60.0, float(minutes) * 60.0)
        self._clear_snooze_internal()
        self._clear_hold_timer()
        self._clear_cooldown_timer()
        self._snooze_until = datetime.now(UTC) + timedelta(seconds=seconds)
        self._snooze_timer = async_call_later(
            self.hass,
            seconds,
            self._async_on_snooze_expired,
        )
        self._manual_override = False
        self._manual_override_off = False
        await self._async_turn_off_room(force=True, target_state=STATE_SNOOZED)
        self._notify_listeners()

    async def async_resume_auto(self) -> None:
        """Clear any emergency, manual override, or snooze and resume automatic lighting."""
        if self._emergency_active:
            await self.async_set_emergency(False)
            return
        self._clear_snooze_internal()
        self._manual_override = False
        self._manual_override_off = False
        await self._async_reconcile(reason="resume_auto")
        self._notify_listeners()

    async def async_set_emergency(self, active: bool) -> None:
        """Activate or deactivate full-brightness Emergency Mode on this room.

        When active, every managed light (primary, secondary, accent) blasts to
        100% / 5000K white immediately—ignoring occupancy, daylight suppression,
        night/mood labels, snooze, manual override, and paused automation.
        When cleared, occupied rooms smoothly resume their active mood and
        unoccupied rooms cleanly turn off.
        """
        if active:
            self._emergency_active = True
            self._clear_hold_timer()
            self._clear_cooldown_timer()
            if self._calibration_timer is not None:
                self._calibration_timer()
                self._calibration_timer = None
            self._manual_override = False
            self._manual_override_off = False
            self._room_state = STATE_EMERGENCY

            await self._light_engine.apply_profile(
                EMERGENCY_PROFILE,
                primary_lights=self.devices.primary_lights,
                secondary_lights=self.devices.secondary_lights,
                accent_lights=self.devices.accent_lights,
                off_lights=(),
                reroll_gradients=False,
            )
            self._last_applied_brightness_pct = 100
            self._last_applied_effective_brightness = (
                1.0 if self.devices.all_lights else 0.0
            )
            self._last_applied_kelvin = 5000
            self._daylight.set_lights_state(
                lights_on=bool(self.devices.all_lights),
                brightness_fraction=self._last_applied_effective_brightness,
                now=time.monotonic(),
            )
            self._fire_event(STATE_EMERGENCY)
            self._notify_listeners()
            return

        if not self._emergency_active:
            return

        self._emergency_active = False
        self._manual_override = False
        self._manual_override_off = False
        self._sensor_occupied = self._compute_any_occupancy_on()

        if self._faker_active:
            await self._async_turn_off_room(
                force=False, target_state=STATE_OFF, calibrate=False
            )
            self._notify_listeners()
            return

        if not self._automation_enabled:
            await self._async_turn_off_room(force=False, target_state=STATE_OFF)
        elif self.is_snoozed:
            await self._async_turn_off_room(force=False, target_state=STATE_SNOOZED)
        elif not self._sensor_occupied:
            await self._async_turn_off_room(force=False, target_state=STATE_OFF)
        elif self._should_suppress_for_daylight():
            await self._async_turn_off_room(
                force=False, target_state=STATE_SUPPRESSED_DAYLIGHT
            )
        else:
            self._room_state = STATE_ON
            await self._async_apply_current_lighting(
                reroll_gradients=False, force_apply=True
            )
            self._fire_event(STATE_ON)

        self._notify_listeners()

    async def async_set_faker(
        self,
        active: bool,
        *,
        lit: bool = False,
        mood: str | None = None,
    ) -> None:
        """Apply or clear whole-home Faker Mode presence simulation on this room.

        Simulates realistic moods without mutating the room's stored `_mood` or
        corrupting learned artificial lux calibration offsets.
        """
        if not active:
            if not self._faker_active:
                return
            self._faker_active = False
            self._faker_lit = False
            self._faker_mood = None
            self._clear_hold_timer()
            self._clear_cooldown_timer()
            self._sensor_occupied = self._compute_any_occupancy_on()
            if self._emergency_active:
                self._notify_listeners()
                return
            if not self._automation_enabled:
                await self._async_turn_off_room(
                    force=False, target_state=STATE_OFF, calibrate=False
                )
            elif self.is_snoozed:
                await self._async_turn_off_room(
                    force=False, target_state=STATE_SNOOZED, calibrate=False
                )
            elif not self._sensor_occupied:
                await self._async_turn_off_room(
                    force=False, target_state=STATE_OFF, calibrate=False
                )
            elif self._should_suppress_for_daylight():
                await self._async_turn_off_room(
                    force=False,
                    target_state=STATE_SUPPRESSED_DAYLIGHT,
                    calibrate=False,
                )
            else:
                self._room_state = STATE_ON
                await self._async_apply_current_lighting(
                    reroll_gradients=False, force_apply=True
                )
                self._fire_event(STATE_ON)
            self._notify_listeners()
            return

        self._faker_active = True
        self._clear_hold_timer()
        self._clear_cooldown_timer()
        if self._calibration_timer is not None:
            self._calibration_timer()
            self._calibration_timer = None
        self._manual_override = False
        self._manual_override_off = False

        if self._emergency_active:
            self._faker_lit = lit
            self._faker_mood = mood if lit else None
            self._notify_listeners()
            return

        if not lit:
            self._faker_lit = False
            self._faker_mood = None
            if self.is_lights_active or self._room_state != STATE_OFF:
                await self._async_turn_off_room(
                    force=False,
                    target_state=STATE_OFF,
                    transition=3.0,
                    calibrate=False,
                )
            self._notify_listeners()
            return

        sim_mood = mood if mood in MOODS_LIST else MOOD_AUTO
        was_lit = self._faker_lit and self._room_state == STATE_FAKER
        self._faker_lit = True
        self._faker_mood = sim_mood

        local_now = dt_util.now()
        local_hour = local_now.hour + local_now.minute / 60.0
        profile = resolve_mood_profile(
            sim_mood,
            sun_elevation=self._read_sun_elevation(),
            local_hour=local_hour,
        )
        primary, secondary, accent, off_lights = self._resolve_lights_for_profile(
            profile, mood_override=sim_mood
        )
        self._room_state = STATE_FAKER
        await self._light_engine.apply_profile(
            profile,
            primary_lights=primary,
            secondary_lights=secondary,
            accent_lights=accent,
            off_lights=off_lights,
            reroll_gradients=not was_lit,
        )
        effective_brightness = self._effective_brightness_fraction(
            profile, primary, secondary, accent
        )
        self._last_applied_brightness_pct = round(effective_brightness * 100)
        self._last_applied_effective_brightness = effective_brightness
        self._last_applied_kelvin = (
            profile.primary.color_temp_kelvin if profile.primary else None
        )
        self._last_harvest_apply_ts = time.monotonic()
        self._daylight.set_lights_state(
            lights_on=effective_brightness > 0.0,
            brightness_fraction=effective_brightness,
            now=time.monotonic(),
        )
        self._fire_event(STATE_FAKER)
        self._notify_listeners()

    async def async_recalibrate(self) -> None:
        """Reset learned artificial lux offset and persist."""
        self._daylight.reset_calibration()
        await self._store.async_save({"estimated_light_lux": 0.0})
        self._evaluate_daylight(force_immediate=False)
        self._notify_listeners()

    # ------------------------------------------------------------------
    # Event Handlers
    # ------------------------------------------------------------------

    @callback
    def _async_on_occupancy_event(self, event: Event) -> None:
        self.hass.async_create_task(self._async_handle_occupancy_change())

    @callback
    def _async_on_door_event(self, event: Event) -> None:
        """React ONLY to door opening (off -> on) as an instant entry trigger.

        Closing a door (on -> off) is intentionally ignored for lighting control
        because closing can mean the person just entered the room and shut the
        door behind them—we only refresh diagnostic sensor state.
        """
        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")
        if new_state is None or new_state.state != HA_STATE_ON:
            self._notify_listeners()
            return
        if old_state is not None and old_state.state == HA_STATE_ON:
            return
        self.hass.async_create_task(self._async_handle_door_entry())

    async def _async_handle_door_entry(self) -> None:
        if self._emergency_active or self._faker_active:
            return
        if not self._automation_enabled or not self._door_entry_enabled:
            return
        if self.is_snoozed or self._manual_override:
            return
        if self._should_suppress_for_daylight():
            if not self.is_lights_active:
                self._room_state = STATE_SUPPRESSED_DAYLIGHT
            self._notify_listeners()
            return

        self._clear_hold_timer()
        self._clear_cooldown_timer()
        if self._room_state != STATE_ON:
            await self._async_activate_on(bypass_daylight=False)

        # If no occupancy sensor is active yet, start the hold timer so lights
        # turn off cleanly if nobody actually stays in the room (occupancy takes
        # over and cancels this timer as soon as PIR/mmWave detects presence).
        if not self._compute_any_occupancy_on():
            self._start_hold_timer(self._occupancy_hold_seconds)
        self._notify_listeners()

    async def _async_handle_occupancy_change(self) -> None:
        occupied_now = self._compute_any_occupancy_on()
        self._sensor_occupied = occupied_now

        if self._emergency_active or self._faker_active or not self._automation_enabled:
            self._notify_listeners()
            return

        if occupied_now:
            self._clear_hold_timer()
            self._clear_cooldown_timer()
            if self.is_snoozed:
                self._room_state = STATE_SNOOZED
                self._notify_listeners()
                return
            if self._manual_override:
                self._notify_listeners()
                return

            if self._should_suppress_for_daylight():
                self._room_state = STATE_SUPPRESSED_DAYLIGHT
                self._notify_listeners()
                return

            if self._room_state != STATE_ON:
                await self._async_activate_on(bypass_daylight=False)
            self._notify_listeners()
        else:
            # All occupancy sensors cleared -> start hold timer before cooldown
            if self.is_lights_active or self._manual_override:
                self._start_hold_timer(self._occupancy_hold_seconds)
            elif self._room_state == STATE_SUPPRESSED_DAYLIGHT:
                self._room_state = STATE_OFF
            self._notify_listeners()

    @callback
    def _async_on_illuminance_event(self, event: Event) -> None:
        self.hass.async_create_task(self._async_handle_daylight_update())

    @callback
    def _async_on_daylight_context_event(self, event: Event) -> None:
        # CRITICAL: Weather and sun updates NEVER pass force_immediate=True!
        # They feed smoothly through the low-pass filter, hysteresis, and dwell engine.
        self.hass.async_create_task(self._async_handle_daylight_update())

    async def _async_handle_daylight_update(self) -> None:
        prev_sufficient = self._daylight.snapshot.sufficient
        snap = self._evaluate_daylight(force_immediate=False)

        if (
            self._emergency_active
            or self._faker_active
            or not self._automation_enabled
            or self.is_snoozed
            or self._manual_override
        ):
            self._notify_listeners()
            return

        if snap.sufficient != prev_sufficient:
            await self._async_reconcile(reason="daylight_state_changed")
        elif self.is_lights_active and self._daylight_harvesting_enabled:
            await self._async_maybe_apply_harvesting()

        self._notify_listeners()

    @callback
    def _async_on_managed_light_event(self, event: Event) -> None:
        entity_id = event.data.get("entity_id")
        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")
        if not entity_id or new_state is None or old_state is None:
            return
        if new_state.state in ("unavailable", "unknown"):
            return

        # Ignore our own service calls!
        ctx_id = event.context.id if event.context else None
        user_id = getattr(event.context, "user_id", None) if event.context else None
        if self._arbitrator.is_own_event(
            ctx_id, entity_id, new_state=new_state.state, user_id=user_id
        ):
            return

        # Detect meaningful human interaction (state flip or manual brightness/color change)
        state_changed = new_state.state != old_state.state
        brightness_changed = (
            new_state.state == HA_STATE_ON
            and old_state.state == HA_STATE_ON
            and abs(
                (new_state.attributes.get("brightness") or 0)
                - (old_state.attributes.get("brightness") or 0)
            )
            >= 15
        )
        if not (state_changed or brightness_changed):
            return

        # Ignore delayed brightness-only reports during unoccupied cooldown fades
        if (
            self._room_state == STATE_COOLDOWN
            and not self._sensor_occupied
            and user_id is None
            and not state_changed
        ):
            return

        self.hass.async_create_task(
            self._async_handle_manual_light_change(entity_id, new_state.state)
        )

    async def _async_handle_manual_light_change(
        self, entity_id: str, new_state_str: str
    ) -> None:
        if self._emergency_active or self._faker_active or not self._automation_enabled:
            return

        if new_state_str == HA_STATE_OFF and self.is_lights_active:
            # Check if ALL managed lights are now off -> user turned off the room!
            any_still_on = any(
                (st := self.hass.states.get(lid)) is not None
                and st.state == HA_STATE_ON
                for lid in self.devices.all_lights
            )
            if not any_still_on:
                _LOGGER.debug(
                    "%s: manual off detected via %s; entering manual override",
                    self.room_name,
                    entity_id,
                )
                self._clear_hold_timer()
                self._clear_cooldown_timer()
                self._arbitrator.release_all_for_owner(self.entry_id)
                self._last_applied_brightness_pct = None
                self._last_applied_effective_brightness = 0.0
                self._daylight.set_lights_state(
                    lights_on=False, brightness_fraction=0.0, now=time.monotonic()
                )
                self._manual_override = True
                self._manual_override_off = True
                self._room_state = STATE_MANUAL_OVERRIDE
                if not self._sensor_occupied:
                    self._start_hold_timer(self._occupancy_hold_seconds)
                self._notify_listeners()
                return

        if new_state_str == HA_STATE_ON and (
            self.is_lights_active or self._room_state == STATE_SUPPRESSED_DAYLIGHT
        ):
            _LOGGER.debug(
                "%s: manual light adjustment detected on %s; pausing auto adjustments",
                self.room_name,
                entity_id,
            )
            self._clear_cooldown_timer()
            self._manual_override = True
            self._manual_override_off = False
            self._room_state = STATE_MANUAL_OVERRIDE
            if not self._sensor_occupied:
                self._start_hold_timer(self._occupancy_hold_seconds)
            self._notify_listeners()

    def _compute_any_tv_on(self) -> bool:
        """Return True if any configured TV / video entity in this room is on."""
        for mp_id in self.devices.media_players:
            st = self.hass.states.get(mp_id)
            if st is None:
                continue
            state_val = str(st.state or "").lower()
            if state_val not in TV_ON_STATES:
                continue
            dev_class = str(st.attributes.get("device_class") or "").lower()
            content_type = str(st.attributes.get("media_content_type") or "").lower()
            app_name = str(st.attributes.get("app_name") or "").strip().lower()
            app_id = str(st.attributes.get("app_id") or "").strip().lower()
            source = str(st.attributes.get("source") or "").strip().lower()
            app_haystack = f"{app_name} {app_id} {source}"
            is_audio_app = any(kw in app_haystack for kw in _AUDIO_APP_KEYWORDS)
            if dev_class == "receiver" and (
                (state_val in ("on", "playing") and is_audio_app)
                or (state_val == "playing" and content_type in _AUDIO_CONTENT_TYPES)
            ):
                continue
            return True
        return False

    def _is_media_player_watching_video(self, st: Any) -> bool:
        """Return True when a TV/media player is actively displaying video or a live-TV app.

        Handles IPTV/live-TV apps such as Init7 (`TV7`), Zattoo, Blue TV, Sky, or Kodi
        that report `idle` with an active `app_name`/`app_id`, as well as smart TVs
        that report `on` instead of `playing`.
        """
        state_val = str(st.state or "").lower()
        content_type = str(st.attributes.get("media_content_type") or "").lower()
        dev_class = str(st.attributes.get("device_class") or "").lower()
        app_name = str(st.attributes.get("app_name") or "").strip()
        app_id = str(st.attributes.get("app_id") or "").strip()
        source = str(st.attributes.get("source") or "").strip()
        app_haystack = f"{app_name} {app_id}".lower()
        is_audio_app = any(kw in app_haystack for kw in _AUDIO_APP_KEYWORDS)

        if content_type in _AUDIO_CONTENT_TYPES:
            return False
        if state_val == "playing":
            return not is_audio_app
        if state_val == "on":
            if is_audio_app:
                return False
            return not (
                dev_class == "receiver"
                and any(kw in source.lower() for kw in _AUDIO_APP_KEYWORDS)
            )
        if state_val == "idle":
            norm_app = app_name.lower()
            norm_id = app_id.lower()
            if (norm_app and norm_app not in _IDLE_HOME_APPS) or (
                norm_id and norm_id not in _IDLE_HOME_APPS
            ):
                return not is_audio_app
            return False
        return False

    @callback
    def _async_on_media_player_event(self, event: Event) -> None:
        if not self._automation_enabled:
            return
        self.hass.async_create_task(self._async_handle_media_change())

    async def _async_handle_media_change(self) -> None:
        prev_tv_on = self._tv_on
        self._tv_on = self._compute_any_tv_on()
        if self._emergency_active or self._faker_active:
            self._notify_listeners()
            return

        mood_changed = False
        if self._auto_movie_enabled:
            any_tv_watching = any(
                (st := self.hass.states.get(mp_id)) is not None
                and self._is_media_player_watching_video(st)
                for mp_id in self.devices.media_players
            )

            # Only trigger auto-movie when it's not bright midday
            sun_elev = self._read_sun_elevation()
            dusk_or_dark = (
                not self._daylight.snapshot.sufficient
                or (sun_elev is not None and sun_elev < 12.0)
            )

            if any_tv_watching and dusk_or_dark and not self._auto_movie_active:
                if self._mood not in (MOOD_MOVIE, MOOD_NIGHT):
                    self._pre_movie_mood = self._mood
                    self._auto_movie_active = True
                    mood_changed = True
                    await self.async_set_mood(MOOD_MOVIE)
            elif not any_tv_watching and self._auto_movie_active:
                self._auto_movie_active = False
                restore = self._pre_movie_mood or MOOD_AUTO
                self._pre_movie_mood = None
                if self._mood == MOOD_MOVIE:
                    mood_changed = True
                    await self.async_set_mood(restore)

        if not mood_changed and self._tv_on != prev_tv_on:
            if (
                self.devices.tv_off_lights
                and self.is_lights_active
                and not self._manual_override
                and not self.is_snoozed
            ):
                await self._async_apply_current_lighting(
                    reroll_gradients=False, force_apply=True
                )
            self._notify_listeners()

    @callback
    def _async_periodic_tick(self, _now: datetime) -> None:
        self.hass.async_create_task(self._async_handle_periodic_tick())

    async def _async_handle_periodic_tick(self) -> None:
        prev_sufficient = self._daylight.snapshot.sufficient
        snap = self._evaluate_daylight(force_immediate=False)

        if (
            self._emergency_active
            or self._faker_active
            or not self._automation_enabled
            or self.is_snoozed
            or self._manual_override
        ):
            self._notify_listeners()
            return

        if snap.sufficient != prev_sufficient:
            await self._async_reconcile(reason="daylight_stability_completed")
        elif self.is_lights_active:
            # Smooth circadian color temperature drift in `auto` mood or harvesting update
            await self._async_maybe_apply_harvesting(check_circadian=True)

        self._notify_listeners()

    # Relevant registry fields that can affect discovery or light role classification
    _RELEVANT_ENTITY_CHANGES = frozenset(
        {
            "area_id",
            "device_id",
            "labels",
            "disabled_by",
            "hidden_by",
            "name",
            "device_class",
            "original_device_class",
        }
    )
    _RELEVANT_DEVICE_CHANGES = frozenset({"area_id", "labels"})

    @callback
    def _async_on_entity_registry_updated(self, event: Event) -> None:
        """Schedule debounced refresh ONLY for relevant non-Lumina entity changes."""
        entity_id = event.data.get("entity_id") or ""
        if not entity_id:
            return
        # Ignore irrelevant domains completely
        domain = entity_id.split(".", 1)[0]
        if domain not in (
            "light",
            "binary_sensor",
            "sensor",
            "media_player",
            "select",
            "remote",
        ):
            return
        # Ignore our own lumina_mood entities!
        entity_reg = er.async_get(self.hass)
        entry = entity_reg.entities.get(entity_id)
        if entry is not None and getattr(entry, "platform", None) == "lumina_mood":
            return
        action = event.data.get("action")
        if action == "update":
            changes = event.data.get("changes") or {}
            if not (set(changes) & self._RELEVANT_ENTITY_CHANGES):
                return
        self._schedule_registry_refresh()

    @callback
    def _async_on_device_registry_updated(self, event: Event) -> None:
        """Schedule debounced refresh ONLY when device area or labels change."""
        action = event.data.get("action")
        if action == "update":
            changes = event.data.get("changes") or {}
            if not (set(changes) & self._RELEVANT_DEVICE_CHANGES):
                return
        self._schedule_registry_refresh()

    @callback
    def _async_on_label_registry_updated(self, _event: Event) -> None:
        """Schedule debounced refresh when HA Labels are created/renamed/deleted."""
        self._schedule_registry_refresh()

    @callback
    def _async_on_area_registry_updated(self, event: Event) -> None:
        """Schedule debounced refresh when a managed Area's labels change."""
        area_id = event.data.get("area_id")
        if area_id and area_id not in self.area_ids:
            return
        self._schedule_registry_refresh()

    def _schedule_registry_refresh(self, *, delay: float = 2.0) -> None:
        """Debounce registry refreshes so bursts coalesce into a single scan."""
        if self._registry_refresh_timer is not None:
            self._registry_refresh_timer()
            self._registry_refresh_timer = None
        self._registry_refresh_timer = async_call_later(
            self.hass,
            delay,
            self._async_run_registry_refresh,
        )

    @callback
    def _async_run_registry_refresh(self, _now: datetime) -> None:
        """Apply debounced device re-discovery; re-attach device listeners only if changed."""
        self._registry_refresh_timer = None
        previous_devices = self.devices
        prev_tv_off = previous_devices.tv_off_lights
        prev_tv_on = self._tv_on
        self._refresh_devices()
        if self.devices != previous_devices:
            self._attach_device_listeners()
            self._sensor_occupied = self._compute_any_occupancy_on()
            self._tv_on = self._compute_any_tv_on()
            if (
                (self.devices.tv_off_lights != prev_tv_off or self._tv_on != prev_tv_on)
                and self.is_lights_active
                and not self._emergency_active
                and not self._faker_active
                and not self._manual_override
                and not self.is_snoozed
                and self._automation_enabled
            ):
                self.hass.async_create_task(
                    self._async_apply_current_lighting(
                        reroll_gradients=False, force_apply=True
                    )
                )
            self._notify_listeners()

    # ------------------------------------------------------------------
    # Timers
    # ------------------------------------------------------------------

    def _start_hold_timer(self, seconds: float) -> None:
        self._clear_hold_timer()
        if seconds <= 0:
            self.hass.async_create_task(self._async_enter_cooldown())
            return
        self._hold_timer = async_call_later(
            self.hass, seconds, self._async_on_hold_expired
        )

    @callback
    def _async_on_hold_expired(self, _now: datetime) -> None:
        self._hold_timer = None
        self.hass.async_create_task(self._async_enter_cooldown())

    async def _async_enter_cooldown(self) -> None:
        if (
            self._sensor_occupied
            or self._emergency_active
            or self._faker_active
            or not self._automation_enabled
        ):
            return
        if self._manual_override and self._manual_override_off:
            # Room vacated -> cleanly clear manual override so next entry works!
            self._manual_override = False
            self._manual_override_off = False
            self._room_state = STATE_OFF
            self._notify_listeners()
            return
        if not self.is_lights_active and not self._manual_override:
            return

        if self._cooldown_seconds <= 0:
            await self._async_finish_cooldown()
            return

        self._room_state = STATE_COOLDOWN
        self._manual_override = False
        if not self._should_suppress_for_daylight():
            profile = self.current_profile.for_cooldown()
            primary, secondary, accent, off_lights = self._resolve_lights_for_profile(
                profile
            )
            await self._light_engine.apply_profile(
                profile,
                primary_lights=primary,
                secondary_lights=secondary,
                accent_lights=accent,
                off_lights=off_lights,
                reroll_gradients=False,
            )
            effective_brightness = self._effective_brightness_fraction(
                profile, primary, secondary, accent
            )
            self._last_applied_brightness_pct = round(effective_brightness * 100)
            self._last_applied_effective_brightness = effective_brightness
            self._daylight.set_lights_state(
                lights_on=effective_brightness > 0.0,
                brightness_fraction=effective_brightness,
                now=time.monotonic(),
            )
            self._fire_event(STATE_COOLDOWN)

        self._clear_cooldown_timer()
        self._cooldown_timer = async_call_later(
            self.hass,
            self._cooldown_seconds,
            self._async_on_cooldown_expired,
        )
        self._notify_listeners()

    @callback
    def _async_on_cooldown_expired(self, _now: datetime) -> None:
        self._cooldown_timer = None
        self.hass.async_create_task(self._async_finish_cooldown())

    async def _async_finish_cooldown(self) -> None:
        if self._sensor_occupied or self._faker_active:
            return
        self._manual_override = False
        self._manual_override_off = False
        await self._async_turn_off_room(force=False, target_state=STATE_OFF)
        self._notify_listeners()

    @callback
    def _async_on_snooze_expired(self, _now: datetime) -> None:
        self._snooze_timer = None
        self._snooze_until = None
        self.hass.async_create_task(self._async_reconcile(reason="snooze_expired"))

    def _clear_snooze_internal(self) -> None:
        if self._snooze_timer is not None:
            self._snooze_timer()
            self._snooze_timer = None
        self._snooze_until = None

    # ------------------------------------------------------------------
    # Internal Reconciliation & Self-Illumination Calibration
    # ------------------------------------------------------------------

    async def _async_reconcile(self, *, reason: str) -> None:
        _LOGGER.debug("%s: reconciling state (%s)", self.room_name, reason)
        if self._emergency_active or self._faker_active:
            return
        if not self._automation_enabled:
            return
        if self.is_snoozed:
            self._room_state = STATE_SNOOZED
            return
        if self._manual_override:
            return

        if self._sensor_occupied:
            if self._should_suppress_for_daylight():
                if self.is_lights_active:
                    await self._async_turn_off_room(
                        force=False,
                        target_state=STATE_SUPPRESSED_DAYLIGHT,
                        transition=6.0,
                    )
                else:
                    self._room_state = STATE_SUPPRESSED_DAYLIGHT
            else:
                if not self.is_lights_active:
                    await self._async_activate_on(bypass_daylight=False)
                else:
                    await self._async_apply_current_lighting(force_apply=False)
        else:
            if self._room_state == STATE_SUPPRESSED_DAYLIGHT:
                self._room_state = STATE_OFF

    async def _async_activate_on(self, *, bypass_daylight: bool) -> None:
        if not bypass_daylight and self._should_suppress_for_daylight():
            self._room_state = STATE_SUPPRESSED_DAYLIGHT
            return

        was_off = not self.is_lights_active
        all_physically_off = not any(
            (st := self.hass.states.get(lid)) is not None and st.state == HA_STATE_ON
            for lid in self.devices.all_lights
        )
        lux_before = self._read_raw_lux()

        self._room_state = STATE_ON
        await self._async_apply_current_lighting(
            reroll_gradients=was_off, force_apply=True
        )
        self._fire_event(STATE_ON)

        if (
            was_off
            and all_physically_off
            and lux_before is not None
            and self._last_applied_effective_brightness >= 0.25
        ):
            self._schedule_self_illumination_measurement(
                lux_before=lux_before,
                brightness_before=0.0,
                brightness_after=self._last_applied_effective_brightness,
            )

    async def _async_turn_off_room(
        self,
        *,
        force: bool,
        target_state: str,
        transition: float = 2.5,
        calibrate: bool = True,
    ) -> None:
        self._clear_hold_timer()
        self._clear_cooldown_timer()
        was_on = self.is_lights_active
        any_physically_on = any(
            (st := self.hass.states.get(lid)) is not None and st.state == HA_STATE_ON
            for lid in self.devices.all_lights
        )
        lux_before = self._read_raw_lux()
        prev_brightness = self._last_applied_effective_brightness if was_on else 0.0

        self._room_state = target_state
        self._last_applied_brightness_pct = None
        self._last_applied_effective_brightness = 0.0
        self._last_applied_kelvin = None
        await self._light_engine.turn_off_lights(
            self.devices.all_lights, force=force, transition=transition
        )
        self._daylight.set_lights_state(
            lights_on=False, brightness_fraction=0.0, now=time.monotonic()
        )
        self._fire_event(target_state)

        if (
            calibrate
            and was_on
            and any_physically_on
            and lux_before is not None
            and prev_brightness >= 0.25
        ):
            self._schedule_self_illumination_measurement(
                lux_before=lux_before,
                brightness_before=prev_brightness,
                brightness_after=0.0,
            )

    def _has_dimmable_lights(self, lights: tuple[str, ...]) -> bool:
        """Return True if at least one light in `lights` supports dimming."""
        return any(not is_onoff_only_light(self.hass, lid) for lid in lights)

    def _effective_brightness_fraction(
        self,
        profile: MoodProfile,
        primary: tuple[str, ...],
        secondary: tuple[str, ...],
        accent: tuple[str, ...],
    ) -> float:
        """Compute physical brightness fraction across managed lights (0.0..1.0).

        Treats active `onoff`-only relays as 1.0 (full output) and inactive/off
        lights as 0.0 so self-illumination subtraction matches real output.
        """
        all_managed = self.devices.all_lights
        if not all_managed:
            return profile.mean_brightness_fraction()

        total_output = 0.0
        for lights, target in (
            (primary, profile.primary),
            (secondary, profile.secondary),
            (accent, profile.accent),
        ):
            if not lights or target is None or target.is_off:
                continue
            target_fraction = max(0.0, min(1.0, target.brightness_pct / 100.0))
            for lid in lights:
                if is_onoff_only_light(self.hass, lid):
                    total_output += 1.0
                else:
                    total_output += target_fraction

        return total_output / len(all_managed)

    async def _async_apply_current_lighting(
        self,
        *,
        reroll_gradients: bool = False,
        force_apply: bool = False,
    ) -> MoodProfile:
        profile = self.current_profile
        primary, secondary, accent, off_lights = self._resolve_lights_for_profile(profile)
        has_dimmable = self._has_dimmable_lights(primary + secondary + accent)
        if self._room_state == STATE_COOLDOWN:
            profile = profile.for_cooldown()
        elif (
            has_dimmable
            and self._daylight_control_enabled
            and self._daylight_harvesting_enabled
            and profile.allow_daylight_suppression
        ):
            profile = profile.with_harvesting(
                self._daylight.snapshot.harvesting_scale,
                transition=(
                    DEFAULT_HARVEST_TRANSITION_SECONDS
                    if not force_apply
                    else 2.5
                ),
            )

        effective_brightness = self._effective_brightness_fraction(
            profile, primary, secondary, accent
        )
        mean_pct = round(effective_brightness * 100)
        primary_kelvin = profile.primary.color_temp_kelvin if profile.primary else None

        await self._light_engine.apply_profile(
            profile,
            primary_lights=primary,
            secondary_lights=secondary,
            accent_lights=accent,
            off_lights=off_lights,
            reroll_gradients=reroll_gradients,
        )
        self._last_applied_brightness_pct = mean_pct
        self._last_applied_effective_brightness = effective_brightness
        self._last_applied_kelvin = primary_kelvin
        self._last_harvest_apply_ts = time.monotonic()
        self._daylight.set_lights_state(
            lights_on=effective_brightness > 0.0,
            brightness_fraction=effective_brightness,
            now=time.monotonic(),
        )
        return profile

    def _resolve_lights_for_profile(
        self,
        profile: MoodProfile,
        *,
        mood_override: str | None = None,
    ) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
        """Return (primary, secondary, accent, off_lights) respecting mood & night tags.

        Rules applied in order:
        1. `lumina_only_<mood>` lights are ONLY allowed ON when one of their moods is active
           (e.g., under-cabinet light tagged `lumina_only_cook` + `lumina_only_clean`).
        2. `lumina_no_<mood>` / `lumina_no_night` / Area `lumina_no_night` lights are ALWAYS
           forced OFF when any of their blocked moods is active.
        3. In `night` or late-night circadian (`auto_night`), if any secondary or accent
           light remains available, primary (overhead) lights are automatically kept OFF.
        """
        effective_mood = self._mood if mood_override is None else mood_override
        is_night = effective_mood == MOOD_NIGHT or profile.name == "auto_night"
        active_moods: set[str] = {effective_mood}
        if is_night:
            active_moods.add(MOOD_NIGHT)
        elif profile.name == "auto_day":
            active_moods.add("day")

        only_map = self.devices.only_moods_by_light
        blocked_map = self.devices.blocked_moods_by_light
        no_night_set = set(self.devices.no_night_lights)
        tv_off_set = set(self.devices.tv_off_lights)

        def _is_allowed(light_id: str) -> bool:
            only_moods = only_map.get(light_id)
            if only_moods and not (active_moods & set(only_moods)):
                return False
            blocked_moods = blocked_map.get(light_id)
            if blocked_moods and (active_moods & set(blocked_moods)):
                return False
            if self._tv_on and light_id in tv_off_set:
                return False
            return not (is_night and light_id in no_night_set)

        off_lights: list[str] = []

        def _filter(lights: tuple[str, ...]) -> tuple[str, ...]:
            allowed: list[str] = []
            for lid in lights:
                if _is_allowed(lid):
                    allowed.append(lid)
                else:
                    off_lights.append(lid)
            return tuple(allowed)

        primary = _filter(self.devices.primary_lights)
        secondary = _filter(self.devices.secondary_lights)
        accent = _filter(self.devices.accent_lights)

        # If ambient/accent lights can illuminate the room at night, keep primary OFF
        if is_night and primary and (secondary or accent):
            off_lights.extend(primary)
            primary = ()

        return primary, secondary, accent, tuple(dict.fromkeys(off_lights))

    async def _async_maybe_apply_harvesting(
        self, *, check_circadian: bool = False
    ) -> None:
        """Apply smooth harvesting / circadian drift only when delta exceeds deadband."""
        now = time.monotonic()
        if (now - self._last_harvest_apply_ts) < DEFAULT_HARVEST_MIN_INTERVAL_SECONDS:
            return

        profile = self.current_profile
        if self._room_state == STATE_COOLDOWN:
            return
        primary, secondary, accent, _off = self._resolve_lights_for_profile(profile)
        if not self._has_dimmable_lights(primary + secondary + accent):
            return
        if (
            self._daylight_control_enabled
            and self._daylight_harvesting_enabled
            and profile.allow_daylight_suppression
        ):
            profile = profile.with_harvesting(
                self._daylight.snapshot.harvesting_scale,
                transition=DEFAULT_HARVEST_TRANSITION_SECONDS,
            )

        target_pct = round(
            self._effective_brightness_fraction(profile, primary, secondary, accent)
            * 100
        )
        target_kelvin = profile.primary.color_temp_kelvin if profile.primary else None

        brightness_delta = (
            abs(target_pct - self._last_applied_brightness_pct)
            if self._last_applied_brightness_pct is not None
            else 100
        )
        kelvin_delta = (
            abs(target_kelvin - self._last_applied_kelvin)
            if check_circadian
            and target_kelvin is not None
            and self._last_applied_kelvin is not None
            else 0
        )

        if brightness_delta >= DEFAULT_HARVEST_BRIGHTNESS_DEADBAND or kelvin_delta >= 120:
            await self._async_apply_current_lighting(
                reroll_gradients=False, force_apply=False
            )

    def _schedule_self_illumination_measurement(
        self,
        *,
        lux_before: float,
        brightness_before: float,
        brightness_after: float,
    ) -> None:
        if self._calibration_timer is not None:
            self._calibration_timer()
            self._calibration_timer = None
        self._pending_calibration_before = (lux_before, brightness_before)

        @callback
        def _measure(_now: datetime) -> None:
            self._calibration_timer = None
            self.hass.async_create_task(
                self._async_complete_calibration(
                    lux_before=lux_before,
                    brightness_before=brightness_before,
                    brightness_after=brightness_after,
                )
            )

        self._calibration_timer = async_call_later(
            self.hass,
            DEFAULT_SELF_ILLUM_MEASURE_DELAY_SECONDS,
            _measure,
        )

    async def _async_complete_calibration(
        self,
        *,
        lux_before: float,
        brightness_before: float,
        brightness_after: float,
    ) -> None:
        lux_after = self._read_raw_lux()
        if lux_after is None:
            return
        updated = self._daylight.record_light_transition_calibration(
            lux_before=lux_before,
            lux_after=lux_after,
            brightness_before=brightness_before,
            brightness_after=brightness_after,
        )
        if updated is not None:
            _LOGGER.debug(
                "%s: calibrated artificial light offset -> %.1f lx",
                self.room_name,
                updated,
            )
            await self._store.async_save({"estimated_light_lux": round(updated, 2)})
            self._evaluate_daylight(force_immediate=False)
            self._notify_listeners()

    # ------------------------------------------------------------------
    # Sensor Readers & Helpers
    # ------------------------------------------------------------------

    def _build_daylight_config(self) -> DaylightConfig:
        return DaylightConfig(
            dark_threshold_lux=self._dark_threshold_lux,
            bright_threshold_lux=self._bright_threshold_lux,
            min_on_dwell_seconds=self._min_on_dwell_minutes * 60.0,
            daylight_harvesting=self._daylight_harvesting_enabled,
        )

    def _should_suppress_for_daylight(self) -> bool:
        if not self._daylight_control_enabled:
            return False
        if not self.current_profile.allow_daylight_suppression:
            return False
        return self._daylight.snapshot.sufficient

    def _evaluate_daylight(self, *, force_immediate: bool) -> DaylightSnapshot:
        return self._daylight.update_environment(
            now=time.monotonic(),
            raw_lux=self._read_raw_lux(),
            sun_elevation=self._read_sun_elevation(),
            cloud_coverage=self._read_cloud_coverage(),
            weather_condition=self._read_weather_condition(),
            force_immediate=force_immediate,
        )

    def _compute_any_occupancy_on(self) -> bool:
        for sensor_id in self.devices.occupancy_sensors:
            st = self.hass.states.get(sensor_id)
            if st is not None and st.state == HA_STATE_ON:
                return True
        return False

    def _read_raw_lux(self) -> float | None:
        readings: list[float] = []
        for sensor_id in self.devices.illuminance_sensors:
            st = self.hass.states.get(sensor_id)
            if st is None:
                continue
            try:
                val = float(st.state)
            except (TypeError, ValueError):
                continue
            if val >= 0:
                readings.append(val)
        if not readings:
            return None
        readings.sort()
        mid = len(readings) // 2
        return readings[mid]

    def _read_sun_elevation(self) -> float | None:
        sun = self.hass.states.get(SUN_ENTITY_ID)
        if sun is None:
            return None
        raw = sun.attributes.get("elevation")
        try:
            return None if raw is None else float(raw)
        except (TypeError, ValueError):
            return None

    def _read_cloud_coverage(self) -> float | None:
        if not self.devices.weather_entity:
            return None
        weather = self.hass.states.get(self.devices.weather_entity)
        if weather is None:
            return None
        raw = weather.attributes.get("cloud_coverage")
        try:
            return None if raw is None else float(raw)
        except (TypeError, ValueError):
            return None

    def _read_weather_condition(self) -> str | None:
        if not self.devices.weather_entity:
            return None
        weather = self.hass.states.get(self.devices.weather_entity)
        if weather is None or weather.state in ("unavailable", "unknown"):
            return None
        return weather.state

    def _fire_event(self, state: str) -> None:
        self.hass.bus.async_fire(
            EVENT_STATE_CHANGED,
            {
                "entry_id": self.entry_id,
                "room": self.room_name,
                "area_id": self.area_id,
                "area_ids": list(self.area_ids),
                "state": state,
                "mood": self._mood,
            },
        )
