"""Central Home Controller coordinating whole-apartment modes across all Lumina rooms."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF as HA_STATE_OFF
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback

from .const import (
    CONF_EMERGENCY_ALL_HA_LIGHTS,
    CONF_EXTRA_EMERGENCY_LIGHTS,
    CONF_NAME,
    DEFAULT_HUB_NAME,
    HUB_STATUS_EMERGENCY,
    HUB_STATUS_NIGHT,
    HUB_STATUS_NORMAL,
    HUB_STATUS_PAUSED,
    MOOD_AUTO,
    MOOD_NIGHT,
    MOODS_LIST,
)
from .controller import RoomController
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

        self._rooms: dict[str, RoomController] = {}
        self._room_unsubs: dict[str, CALLBACK_TYPE] = {}
        self._listeners: set[ListenerCallback] = set()

        self._night_mode: bool = False
        self._pre_night_moods: dict[str, str] = {}
        self._emergency_mode: bool = False
        self._extra_emergency_turned_on: list[str] = []
        self._home_mood: str = MOOD_AUTO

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
        """Return aggregate status (`emergency` | `night` | `paused` | `normal`)."""
        if self._emergency_mode:
            return HUB_STATUS_EMERGENCY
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

    # ------------------------------------------------------------------
    # Whole-Home Control Actions
    # ------------------------------------------------------------------

    async def async_set_night_mode(self, enabled: bool) -> None:
        """Toggle whole-apartment Night Mode across every Lumina Mood room."""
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
        self._notify_listeners()

    async def async_set_home_mood(self, mood: str) -> None:
        """Apply a mood across every Lumina Mood room."""
        if mood not in MOODS_LIST:
            _LOGGER.warning("Ignoring unknown home mood '%s'", mood)
            return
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
        rooms = self.rooms
        if rooms:
            await asyncio.gather(
                *(r.async_set_automation_enabled(enabled) for r in rooms)
            )
        self._notify_listeners()

    async def async_resume_all_auto(self) -> None:
        """Clear emergency, manual overrides, and snoozes across all rooms."""
        if self._emergency_mode:
            await self.async_set_emergency_mode(False)
        rooms = self.rooms
        if rooms:
            await asyncio.gather(*(r.async_resume_auto() for r in rooms))
        self._notify_listeners()
