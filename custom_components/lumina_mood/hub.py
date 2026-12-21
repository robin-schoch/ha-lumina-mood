"""Central Home Controller coordinating whole-apartment modes across all Lumina rooms."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF as HA_STATE_OFF
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    CONF_EMERGENCY_ALL_HA_LIGHTS,
    CONF_EXTRA_EMERGENCY_LIGHTS,
    CONF_FAKER_EXCLUDED_AREAS,
    CONF_NAME,
    DEFAULT_HUB_NAME,
    HUB_STATUS_EMERGENCY,
    HUB_STATUS_FAKER,
    HUB_STATUS_NIGHT,
    HUB_STATUS_NORMAL,
    HUB_STATUS_PAUSED,
    MOOD_AUTO,
    MOOD_NIGHT,
    MOODS_LIST,
    SUN_ENTITY_ID,
)
from .controller import RoomController
from .faker import FakerAction, FakerEngine, FakerRoomInfo, classify_faker_room
from .light_engine import LightArbitrator, LightEngine
from .moods import EMERGENCY_PROFILE

_LOGGER = logging.getLogger(__name__)

ListenerCallback = Callable[[], None]


class HubController:
    """Whole-home central controller coordinating all Lumina Mood rooms."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        arbitrator: LightArbitrator,
    ) -> None:
        """Initialize the central home controller."""
        self.hass = hass
        self.entry = entry
        self._arbitrator = arbitrator
        self._light_engine = LightEngine(hass, entry.entry_id, arbitrator)

        merged = {**entry.data, **entry.options}
        self.hub_name: str = merged.get(CONF_NAME) or entry.title or DEFAULT_HUB_NAME
        self._extra_emergency_lights: tuple[str, ...] = tuple(
            merged.get(CONF_EXTRA_EMERGENCY_LIGHTS) or ()
        )
        self._emergency_all_ha_lights: bool = bool(
            merged.get(CONF_EMERGENCY_ALL_HA_LIGHTS, False)
        )
        self._faker_excluded_areas: tuple[str, ...] = tuple(
            merged.get(CONF_FAKER_EXCLUDED_AREAS) or ()
        )

        self._rooms: dict[str, RoomController] = {}
        self._room_unsubs: dict[str, CALLBACK_TYPE] = {}
        self._listeners: set[ListenerCallback] = set()

        self._night_mode: bool = False
        self._pre_night_moods: dict[str, str] = {}
        self._emergency_mode: bool = False
        self._extra_emergency_turned_on: list[str] = []
        self._home_mood: str = MOOD_AUTO

        self._faker_mode: bool = False
        self._faker_engine = FakerEngine()
        self._faker_timer: CALLBACK_TYPE | None = None
        self._faker_last_action: FakerAction | None = None
        self._faker_next_tick_at: datetime | None = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def entry_id(self) -> str:
        """Return config entry ID."""
        return self.entry.entry_id

    @property
    def rooms(self) -> list[RoomController]:
        """Return all attached room controllers sorted by room name."""
        return sorted(self._rooms.values(), key=lambda c: c.room_name.lower())

    @property
    def available_moods(self) -> list[str]:
        """Return selectable whole-home moods."""
        return list(MOODS_LIST)

    @property
    def night_mode(self) -> bool:
        """Return True if whole-home Night Mode is active."""
        if self._night_mode:
            return True
        rooms = self.rooms
        return bool(rooms) and all(r.mood == MOOD_NIGHT for r in rooms)

    @property
    def emergency_mode(self) -> bool:
        """Return True if whole-home Emergency Mode is active."""
        return self._emergency_mode

    @property
    def faker_mode(self) -> bool:
        """Return True if whole-home Faker Mode (presence simulation) is active."""
        return self._faker_mode

    @property
    def faker_phase(self) -> str | None:
        """Return the current Faker simulation phase, or None when inactive."""
        if not self._faker_mode or self._faker_last_action is None:
            return None
        return self._faker_last_action.phase

    @property
    def faker_summary(self) -> str | None:
        """Return human-readable summary of Faker Mode's current activity."""
        if not self._faker_mode or self._faker_last_action is None:
            return None
        return self._faker_last_action.summary

    @property
    def faker_active_rooms(self) -> dict[str, str]:
        """Return mapping of room entry_id -> simulated mood currently lit by Faker."""
        if not self._faker_mode or self._faker_last_action is None:
            return {}
        return dict(self._faker_last_action.active_rooms)

    @property
    def faker_next_change_at(self) -> str | None:
        """Return ISO timestamp for the next scheduled Faker simulation step."""
        if not self._faker_mode or self._faker_next_tick_at is None:
            return None
        return self._faker_next_tick_at.isoformat()

    @property
    def faker_excluded_areas(self) -> tuple[str, ...]:
        """Return HA area IDs explicitly excluded from Faker Mode."""
        return self._faker_excluded_areas

    @property
    def current_home_mood(self) -> str:
        """Return shared mood if all rooms agree, else the last selected home mood."""
        rooms = self.rooms
        if rooms:
            moods = {r.mood for r in rooms}
            if len(moods) == 1:
                return next(iter(moods))
        return self._home_mood

    @property
    def any_lights_active(self) -> bool:
        """Return True if any managed room currently has active lights."""
        return any(r.is_lights_active for r in self.rooms)

    @property
    def any_automation_enabled(self) -> bool:
        """Return True if any managed room currently has automation enabled."""
        rooms = self.rooms
        if not rooms:
            return True
        return any(r.automation_enabled for r in rooms)

    @property
    def any_room_occupied(self) -> bool:
        """Return True if any managed room is currently occupied."""
        return any(r.is_occupied for r in self.rooms)

    @property
    def home_status(self) -> str:
        """Return aggregate status (`emergency` | `faker` | `night` | `paused` | `normal`)."""
        if self._emergency_mode:
            return HUB_STATUS_EMERGENCY
        if self._faker_mode:
            return HUB_STATUS_FAKER
        if self.night_mode:
            return HUB_STATUS_NIGHT
        if self.rooms and not self.any_automation_enabled:
            return HUB_STATUS_PAUSED
        return HUB_STATUS_NORMAL

    @property
    def diagnostic_attributes(self) -> dict[str, Any]:
        """Return apartment-wide diagnostic summary for HA dashboards."""
        rooms = self.rooms
        return {
            "status": self.home_status,
            "night_mode": self.night_mode,
            "emergency_mode": self._emergency_mode,
            "faker_mode": self._faker_mode,
            "faker_phase": self.faker_phase,
            "faker_summary": self.faker_summary,
            "faker_active_rooms": self.faker_active_rooms,
            "faker_next_change_at": self.faker_next_change_at,
            "faker_excluded_areas": list(self._faker_excluded_areas),
            "home_mood": self.current_home_mood,
            "room_count": len(rooms),
            "active_rooms": [r.room_name for r in rooms if r.is_lights_active],
            "occupied_rooms": [r.room_name for r in rooms if r.is_occupied],
            "rooms": [
                {
                    "name": r.room_name,
                    "entry_id": r.entry_id,
                    "state": r.room_state,
                    "mood": r.mood,
                    "occupied": r.is_occupied,
                    "automation": r.automation_enabled,
                    "lights": len(r.devices.all_lights),
                    "night_lock": r.night_lock_enabled,
                    "night_locked": r.is_night_locked,
                    "faker_active": r.is_faker_active,
                    "faker_lit": r.is_faker_lit,
                    "faker_mood": r.faker_mood,
                }
                for r in rooms
            ],
            "extra_emergency_lights": list(self._extra_emergency_lights),
            "emergency_all_ha_lights": self._emergency_all_ha_lights,
        }

    # ------------------------------------------------------------------
    # Lifecycle & Room Attachment
    # ------------------------------------------------------------------

    def add_listener(self, listener: ListenerCallback) -> CALLBACK_TYPE:
        """Subscribe a Hub entity callback to state updates."""
        self._listeners.add(listener)

        @callback
        def _remove() -> None:
            self._listeners.discard(listener)

        return _remove

    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            listener()

    def attach_room(self, controller: RoomController) -> None:
        """Attach a RoomController so the Hub observes and coordinates it."""
        if controller.entry_id in self._rooms:
            return
        self._rooms[controller.entry_id] = controller
        self._room_unsubs[controller.entry_id] = controller.add_listener(
            self._on_room_updated
        )
        if self._emergency_mode and not controller.is_emergency:
            self.hass.async_create_task(controller.async_set_emergency(True))
        elif self._faker_mode and not controller.is_faker_active:
            sim_mood = self.faker_active_rooms.get(controller.entry_id)
            self.hass.async_create_task(
                controller.async_set_faker(
                    True, lit=sim_mood is not None, mood=sim_mood
                )
            )
        self._notify_listeners()

    def detach_room(self, entry_id: str) -> None:
        """Detach a RoomController on unload."""
        unsub = self._room_unsubs.pop(entry_id, None)
        if unsub is not None:
            unsub()
        self._rooms.pop(entry_id, None)
        self._pre_night_moods.pop(entry_id, None)
        self._notify_listeners()

    @callback
    def _on_room_updated(self) -> None:
        """Reflect room state changes onto Hub entities."""
        rooms = self.rooms
        if self._night_mode and rooms and all(r.mood != MOOD_NIGHT for r in rooms):
            self._night_mode = False
        self._notify_listeners()

    async def async_start(self) -> None:
        """Start the central controller."""
        self._notify_listeners()

    async def async_stop(self) -> None:
        """Stop the central controller and clean up subscriptions."""
        self._clear_faker_timer()
        if self._emergency_mode:
            await self.async_set_emergency_mode(False)
        for entry_id in list(self._room_unsubs):
            unsub = self._room_unsubs.pop(entry_id)
            unsub()
        self._rooms.clear()
        self._arbitrator.release_all_for_owner(self.entry_id)

    def restore_night_mode(self, enabled: bool) -> None:
        """Restore persisted Night Mode flag silently on boot."""
        self._night_mode = enabled
        if enabled:
            self._home_mood = MOOD_NIGHT

    def restore_faker_mode(self, enabled: bool) -> None:
        """Restore persisted Faker Mode flag on boot and schedule deferred start."""
        if not enabled:
            self._faker_mode = False
            self._clear_faker_timer()
            return
        self._faker_mode = True
        self._night_mode = False
        self._schedule_faker_timer(3.0)

    # ------------------------------------------------------------------
    # Faker Mode (Presence Simulation / Burglar Deterrent)
    # ------------------------------------------------------------------

    def _clear_faker_timer(self) -> None:
        if self._faker_timer is not None:
            self._faker_timer()
            self._faker_timer = None
        self._faker_next_tick_at = None

    def _schedule_faker_timer(self, delay_seconds: float) -> None:
        self._clear_faker_timer()
        delay = max(1.0, float(delay_seconds))
        self._faker_next_tick_at = datetime.now(UTC) + timedelta(seconds=delay)
        self._faker_timer = async_call_later(
            self.hass,
            delay,
            self._async_on_faker_timer,
        )

    @callback
    def _async_on_faker_timer(self, _now: datetime) -> None:
        self._faker_timer = None
        self._faker_next_tick_at = None
        if not self._faker_mode or self._emergency_mode:
            return
        self.hass.async_create_task(self._async_run_faker_step())

    def _read_sun_elevation(self) -> float | None:
        sun = self.hass.states.get(SUN_ENTITY_ID)
        if sun is None:
            return None
        raw = sun.attributes.get("elevation")
        try:
            return None if raw is None else float(raw)
        except (TypeError, ValueError):
            return None

    def _build_faker_rooms(self) -> list[FakerRoomInfo]:
        excluded_areas = set(self._faker_excluded_areas)
        info_list: list[FakerRoomInfo] = []
        for room in self.rooms:
            explicitly_excluded = room.is_faker_excluded_by_area or bool(
                excluded_areas & set(room.area_ids)
            )
            info_list.append(
                FakerRoomInfo(
                    entry_id=room.entry_id,
                    name=room.room_name,
                    role=classify_faker_room(room.room_name, room.area_ids),
                    has_lights=bool(room.devices.all_lights),
                    daylight_sufficient=room.daylight_snapshot.sufficient,
                    explicitly_excluded=explicitly_excluded,
                )
            )
        return info_list

    async def _async_run_faker_step(self) -> None:
        if not self._faker_mode or self._emergency_mode:
            return
        action = self._faker_engine.step(
            now_local=dt_util.now(),
            now_ts=time.monotonic(),
            rooms=self._build_faker_rooms(),
            sun_elevation=self._read_sun_elevation(),
        )
        self._faker_last_action = action
        rooms = self.rooms
        if rooms:
            await asyncio.gather(
                *(
                    r.async_set_faker(
                        True,
                        lit=r.entry_id in action.active_rooms,
                        mood=action.active_rooms.get(r.entry_id),
                    )
                    for r in rooms
                )
            )
        if self._faker_mode and not self._emergency_mode:
            self._schedule_faker_timer(action.next_step_seconds)
        self._notify_listeners()

    async def async_set_faker_mode(self, enabled: bool) -> None:
        """Enable or disable whole-home Faker Mode presence simulation."""
        if enabled:
            self._faker_mode = True
            self._night_mode = False
            self._pre_night_moods.clear()
            self._faker_engine.reset()
            self._clear_faker_timer()
            if self._emergency_mode:
                # Emergency takes priority; Faker will start once Emergency ends
                self._notify_listeners()
                return
            await self._async_run_faker_step()
            return

        was_active = self._faker_mode
        self._faker_mode = False
        self._clear_faker_timer()
        self._faker_engine.reset()
        self._faker_last_action = None
        if was_active or any(r.is_faker_active for r in self.rooms):
            rooms = self.rooms
            if rooms:
                await asyncio.gather(*(r.async_set_faker(False) for r in rooms))
        self._notify_listeners()

    # ------------------------------------------------------------------
    # Whole-Home Control Actions
    # ------------------------------------------------------------------

    async def async_set_night_mode(self, enabled: bool) -> None:
        """Toggle whole-apartment Night Mode across every Lumina Mood room."""
        if enabled and self._faker_mode:
            await self.async_set_faker_mode(False)
        rooms = self.rooms
        if enabled:
            self._night_mode = True
            self._home_mood = MOOD_NIGHT
            self._pre_night_moods = {
                r.entry_id: (r.mood if r.mood != MOOD_NIGHT else MOOD_AUTO)
                for r in rooms
            }
            if rooms:
                await asyncio.gather(*(r.async_set_mood(MOOD_NIGHT) for r in rooms))
        else:
            self._night_mode = False
            restored_moods: list[str] = []
            tasks = []
            for r in rooms:
                if r.is_night_locked:
                    continue
                target_mood = self._pre_night_moods.get(r.entry_id, MOOD_AUTO)
                if target_mood == MOOD_NIGHT:
                    target_mood = MOOD_AUTO
                restored_moods.append(target_mood)
                tasks.append(r.async_set_mood(target_mood))
            self._pre_night_moods.clear()
            if tasks:
                await asyncio.gather(*tasks)
            if restored_moods:
                self._home_mood = (
                    restored_moods[0]
                    if len(set(restored_moods)) == 1
                    else MOOD_AUTO
                )
            elif any(r.mood == MOOD_NIGHT for r in rooms):
                self._home_mood = MOOD_NIGHT
            else:
                self._home_mood = MOOD_AUTO
        self._notify_listeners()

    def _collect_extra_emergency_lights(self) -> list[str]:
        """Return additional light.* entities outside Lumina rooms for Emergency Mode."""
        managed: set[str] = set()
        for room in self.rooms:
            managed.update(room.devices.all_lights)

        extra: list[str] = []
        seen: set[str] = set()
        for lid in self._extra_emergency_lights:
            if lid not in managed and lid not in seen:
                seen.add(lid)
                extra.append(lid)

        if self._emergency_all_ha_lights:
            for lid in sorted(self.hass.states.async_entity_ids("light")):
                if lid in managed or lid in seen:
                    continue
                st = self.hass.states.get(lid)
                if st is None or st.state in ("unavailable", "unknown"):
                    continue
                seen.add(lid)
                extra.append(lid)

        return extra

    async def async_set_emergency_mode(self, enabled: bool) -> None:
        """Turn ALL lights everywhere to 100% / 5000K white, or cleanly restore."""
        rooms = self.rooms
        if enabled:
            self._emergency_mode = True
            if self._faker_mode:
                self._clear_faker_timer()
            _LOGGER.info(
                "%s: Emergency Mode activated across %d room(s)",
                self.hub_name,
                len(rooms),
            )
            tasks = [r.async_set_emergency(True) for r in rooms]

            extra_lights = self._collect_extra_emergency_lights()
            if extra_lights:
                self._extra_emergency_turned_on = [
                    lid
                    for lid in extra_lights
                    if (st := self.hass.states.get(lid)) is None
                    or st.state == HA_STATE_OFF
                ]
                tasks.append(
                    self._light_engine.apply_profile(
                        EMERGENCY_PROFILE,
                        primary_lights=tuple(extra_lights),
                        secondary_lights=(),
                        accent_lights=(),
                        off_lights=(),
                        reroll_gradients=False,
                    )
                )

            if tasks:
                await asyncio.gather(*tasks)
            self._notify_listeners()
            return

        if not self._emergency_mode and not any(r.is_emergency for r in rooms):
            return

        self._emergency_mode = False
        _LOGGER.info(
            "%s: Emergency Mode cleared; restoring normal lighting across %d room(s)",
            self.hub_name,
            len(rooms),
        )
        tasks = [r.async_set_emergency(False) for r in rooms]
        if self._extra_emergency_turned_on:
            to_turn_off = list(self._extra_emergency_turned_on)
            self._extra_emergency_turned_on.clear()
            tasks.append(
                self._light_engine.turn_off_lights(
                    to_turn_off, force=False, transition=1.0
                )
            )
        else:
            self._arbitrator.release_all_for_owner(self.entry_id)

        if tasks:
            await asyncio.gather(*tasks)
        if self._faker_mode:
            await self._async_run_faker_step()
            return
        self._notify_listeners()

    async def async_set_home_mood(self, mood: str) -> None:
        """Apply a mood across every Lumina Mood room."""
        if mood not in MOODS_LIST:
            _LOGGER.warning("Ignoring unknown home mood '%s'", mood)
            return
        if self._faker_mode:
            await self.async_set_faker_mode(False)
        if mood == MOOD_NIGHT:
            await self.async_set_night_mode(True)
            return
        self._night_mode = False
        self._pre_night_moods.clear()
        self._home_mood = mood
        targets = [r for r in self.rooms if not r.is_night_locked]
        if targets:
            await asyncio.gather(*(r.async_set_mood(mood) for r in targets))
        self._notify_listeners()

    async def async_set_all_lights(self, turn_on: bool) -> None:
        """Turn all room lights ON or OFF across the whole apartment."""
        if self._faker_mode:
            await self.async_set_faker_mode(False)
        if not turn_on and self._emergency_mode:
            await self.async_set_emergency_mode(False)
        rooms = self.rooms
        if rooms:
            if turn_on:
                targets = [r for r in rooms if not r.is_night_locked]
                if targets:
                    await asyncio.gather(*(r.async_manual_turn_on() for r in targets))
            else:
                await asyncio.gather(*(r.async_manual_turn_off() for r in rooms))
        self._notify_listeners()

    async def async_set_all_automation(self, enabled: bool) -> None:
        """Enable or pause automation across every Lumina Mood room."""
        if not enabled and self._faker_mode:
            await self.async_set_faker_mode(False)
        rooms = self.rooms
        if rooms:
            await asyncio.gather(
                *(r.async_set_automation_enabled(enabled) for r in rooms)
            )
        self._notify_listeners()

    async def async_resume_all_auto(self) -> None:
        """Clear emergency, faker, manual overrides, and snoozes across all rooms."""
        if self._faker_mode:
            await self.async_set_faker_mode(False)
        if self._emergency_mode:
            await self.async_set_emergency_mode(False)
        rooms = self.rooms
        if rooms:
            await asyncio.gather(*(r.async_resume_auto() for r in rooms))
        self._notify_listeners()
