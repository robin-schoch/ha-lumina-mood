"""Race-free shared light arbitrator and capability-aware light engine."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import defaultdict
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_TRANSITION,
    ColorMode,
)
from homeassistant.components.light import (
    DOMAIN as LIGHT_DOMAIN,
)
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_OPTION,
    SERVICE_SELECT_OPTION,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
)
from homeassistant.core import Context, HomeAssistant

from .discovery import gradient_select_entity_id
from .moods import LightTarget, MoodProfile

_LOGGER = logging.getLogger(__name__)

# Color modes supporting tunable white (color_temp_kelvin)
COLOR_TEMP_MODES: frozenset[str] = frozenset(
    {ColorMode.COLOR_TEMP, "color_temp"}
)
RGB_CAPABLE_MODES: frozenset[str] = frozenset(
    {ColorMode.RGB, ColorMode.RGBW, ColorMode.RGBWW, ColorMode.HS, ColorMode.XY, "rgb", "rgbw", "rgbww", "hs", "xy"}
)
BRIGHTNESS_ONLY_MODES: frozenset[str] = frozenset(
    {ColorMode.BRIGHTNESS, "brightness"}
)
ONOFF_ONLY_MODES: frozenset[str] = frozenset({ColorMode.ONOFF, "onoff"})

# How long to ignore state changes triggered by our own commands (seconds)
OWN_COMMAND_GRACE_SECONDS = 12.0


class LightArbitrator:
    """Per-HomeAssistant reference counter and command-origin tracker for shared lights.

    Ensures a hallway or open-plan light shared by two rooms is never turned off
    while another room still actively claims it, and tracks Lumina-originated
    HA Context IDs so manual wall-switch overrides are detected accurately.
    """

    def __init__(self) -> None:
        """Initialize the arbitrator."""
        self._lock = asyncio.Lock()
        self._claims: dict[str, set[str]] = defaultdict(set)
        self._recent_contexts: dict[str, float] = {}
        self._recent_entity_writes: dict[str, tuple[str, float]] = {}

    @property
    def lock(self) -> asyncio.Lock:
        """Return the shared async lock."""
        return self._lock

    def claim(self, owner_id: str, light_id: str) -> None:
        """Record that `owner_id` currently needs `light_id` ON."""
        self._claims[light_id].add(owner_id)

    def release(self, owner_id: str, light_id: str, *, force: bool = False) -> bool:
        """Release `owner_id`'s claim on `light_id`.

        Returns True if the light may now be turned OFF (no remaining claims, or force=True).
        """
        if force:
            self._claims.pop(light_id, None)
            return True
        owners = self._claims.get(light_id)
        if not owners:
            return False
        owners.discard(owner_id)
        if not owners:
            self._claims.pop(light_id, None)
            return True
        return False

    def release_all_for_owner(self, owner_id: str) -> list[str]:
        """Release all claims held by an owner (e.g. during unload)."""
        released: list[str] = []
        for light_id in list(self._claims):
            owners = self._claims[light_id]
            if owner_id in owners:
                owners.discard(owner_id)
                if not owners:
                    self._claims.pop(light_id, None)
                    released.append(light_id)
        return released

    def active_owners(self, light_id: str) -> frozenset[str]:
        """Return the set of owner IDs currently claiming a light."""
        return frozenset(self._claims.get(light_id, ()))

    def create_context(
        self,
        entity_ids: list[str] | tuple[str, ...],
        *,
        expected_state: str = "on",
        grace_seconds: float | None = None,
    ) -> Context:
        """Create and register a tagged HA Context for an outgoing Lumina command."""
        now = time.monotonic()
        self._prune_recent(now)
        ttl = (
            OWN_COMMAND_GRACE_SECONDS
            if grace_seconds is None
            else max(OWN_COMMAND_GRACE_SECONDS, float(grace_seconds))
        )
        ctx = Context()
        self._recent_contexts[ctx.id] = now + ttl
        for eid in entity_ids:
            self._recent_entity_writes[eid] = (
                expected_state,
                now + ttl,
            )
        return ctx

    def is_own_event(
        self,
        context_id: str | None,
        entity_id: str,
        *,
        new_state: str | None = None,
        user_id: str | None = None,
    ) -> bool:
        """Return True if a state change event originated from Lumina Mood.

        Matches exact HA Context IDs first, then allows delayed bridge echoes
        (e.g. Hue/Zigbee2MQTT reporting back without our context_id) ONLY when
        there is no human user_id and the reported state matches what Lumina
        commanded.
        """
        now = time.monotonic()
        self._prune_recent(now)
        if context_id and context_id in self._recent_contexts:
            return True
        if user_id is not None:
            return False
        write_info = self._recent_entity_writes.get(entity_id)
        if write_info is None:
            return False
        expected_state, expires = write_info
        if now > expires:
            return False
        return new_state is None or new_state == expected_state

    def _prune_recent(self, now: float) -> None:
        expired_ctx = [cid for cid, exp in self._recent_contexts.items() if now > exp]
        for cid in expired_ctx:
            self._recent_contexts.pop(cid, None)
        expired_ent = [
            eid for eid, (_, exp) in self._recent_entity_writes.items() if now > exp
        ]
        for eid in expired_ent:
            self._recent_entity_writes.pop(eid, None)


def is_onoff_only_light(hass: HomeAssistant, light_id: str) -> bool:
    """Return True if a light entity only supports on/off (non-dimmable)."""
    state = hass.states.get(light_id)
    if state is None:
        return False
    raw_modes = state.attributes.get(ATTR_SUPPORTED_COLOR_MODES)
    if not raw_modes:
        return False
    supported_modes = {str(m) for m in raw_modes}
    return bool(supported_modes) and supported_modes.issubset(ONOFF_ONLY_MODES)


def build_turn_on_payload(
    hass: HomeAssistant,
    light_id: str,
    target: LightTarget,
    *,
    is_gradient_active: bool = False,
) -> dict[str, Any]:
    """Build a capability-safe `light.turn_on` payload for a specific light entity."""
    payload: dict[str, Any] = {ATTR_ENTITY_ID: light_id}
    state = hass.states.get(light_id)
    supported_modes: set[str] = set()
    if state is not None:
        raw_modes = state.attributes.get(ATTR_SUPPORTED_COLOR_MODES)
        if raw_modes:
            supported_modes = {str(m) for m in raw_modes}

    # On/off-only relay or smart plug
    if is_onoff_only_light(hass, light_id):
        return payload

    payload[ATTR_BRIGHTNESS] = target.brightness_255
    if target.transition is not None and target.transition >= 0:
        payload[ATTR_TRANSITION] = target.transition

    # If a Hue/Zigbee gradient scene was just selected, only send brightness + transition
    # so we don't overwrite the gradient with a flat color!
    if is_gradient_active:
        return payload

    # Brightness-only dimmable bulb
    if supported_modes and supported_modes.issubset(BRIGHTNESS_ONLY_MODES | ONOFF_ONLY_MODES):
        return payload

    # Prefer color_temp_kelvin when supported (vastly more natural than RGB white!)
    if target.color_temp_kelvin is not None and (
        not supported_modes or bool(supported_modes & COLOR_TEMP_MODES)
    ):
        min_k = state.attributes.get("min_color_temp_kelvin") if state else None
        max_k = state.attributes.get("max_color_temp_kelvin") if state else None
        kelvin = target.color_temp_kelvin
        if isinstance(min_k, (int, float)):
            kelvin = max(int(min_k), kelvin)
        if isinstance(max_k, (int, float)):
            kelvin = min(int(max_k), kelvin)
        payload[ATTR_COLOR_TEMP_KELVIN] = kelvin
    elif target.rgb_color is not None and (
        not supported_modes or bool(supported_modes & RGB_CAPABLE_MODES)
    ):
        payload[ATTR_RGB_COLOR] = list(target.rgb_color)

    return payload


class LightEngine:
    """Executes MoodProfiles onto a room's lights via the shared LightArbitrator."""

    def __init__(
        self,
        hass: HomeAssistant,
        owner_id: str,
        arbitrator: LightArbitrator,
    ) -> None:
        """Initialize the room light engine."""
        self._hass = hass
        self._owner_id = owner_id
        self._arbitrator = arbitrator
        self._active_gradient_choice: dict[str, str] = {}

    async def apply_profile(
        self,
        profile: MoodProfile,
        *,
        primary_lights: tuple[str, ...],
        secondary_lights: tuple[str, ...],
        accent_lights: tuple[str, ...],
        off_lights: tuple[str, ...] = (),
        reroll_gradients: bool = False,
    ) -> None:
        """Apply a MoodProfile across primary, secondary, accent, and off light groups."""
        async with self._arbitrator.lock:
            tasks = [
                self._apply_group(primary_lights, profile.primary, reroll_gradients=False),
                self._apply_group(
                    secondary_lights, profile.secondary, reroll_gradients=False
                ),
                self._apply_group(
                    accent_lights, profile.accent, reroll_gradients=reroll_gradients
                ),
            ]
            if off_lights:
                tasks.append(self._apply_group(off_lights, None, reroll_gradients=False))
            await asyncio.gather(*tasks)

    async def turn_off_lights(
        self,
        lights: tuple[str, ...],
        *,
        force: bool = False,
        transition: float | None = 2.0,
    ) -> None:
        """Release claims and turn off lights no longer claimed by any room."""
        if not lights:
            return
        async with self._arbitrator.lock:
            to_turn_off: list[str] = []
            for light_id in lights:
                if self._arbitrator.release(self._owner_id, light_id, force=force) or force:
                    to_turn_off.append(light_id)

            if not to_turn_off:
                return

            ctx = self._arbitrator.create_context(
                to_turn_off,
                expected_state="off",
                grace_seconds=OWN_COMMAND_GRACE_SECONDS
                + max(0.0, float(transition or 0.0)),
            )
            await asyncio.gather(
                *(
                    self._call_turn_off(light_id, transition=transition, context=ctx)
                    for light_id in to_turn_off
                )
            )

    async def _apply_group(
        self,
        lights: tuple[str, ...],
        target: LightTarget | None,
        *,
        reroll_gradients: bool,
    ) -> None:
        if not lights:
            return

        if target is None or target.is_off:
            to_off = [
                lid
                for lid in lights
                if self._arbitrator.release(self._owner_id, lid, force=False)
            ]
            if to_off:
                off_transition = target.transition if target else 2.5
                ctx = self._arbitrator.create_context(
                    to_off,
                    expected_state="off",
                    grace_seconds=OWN_COMMAND_GRACE_SECONDS
                    + max(0.0, float(off_transition)),
                )
                await asyncio.gather(
                    *(
                        self._call_turn_off(
                            lid,
                            transition=off_transition,
                            context=ctx,
                        )
                        for lid in to_off
                    )
                )
            return

        ctx = self._arbitrator.create_context(
            lights,
            grace_seconds=OWN_COMMAND_GRACE_SECONDS
            + max(0.0, float(target.transition or 0.0)),
        )
        await asyncio.gather(
            *(
                self._apply_single_light(
                    lid, target, context=ctx, reroll_gradient=reroll_gradients
                )
                for lid in lights
            )
        )

    async def _apply_single_light(
        self,
        light_id: str,
        target: LightTarget,
        *,
        context: Context,
        reroll_gradient: bool,
    ) -> None:
        self._arbitrator.claim(self._owner_id, light_id)
        gradient_used = False

        if target.gradient_palette:
            select_id = gradient_select_entity_id(light_id)
            select_state = self._hass.states.get(select_id)
            if select_state is not None:
                available_options = select_state.attributes.get("options") or []
                matching = [
                    opt for opt in target.gradient_palette if opt in available_options
                ]
                if matching:
                    chosen = self._active_gradient_choice.get(light_id)
                    if reroll_gradient or chosen not in matching:
                        chosen = random.choice(matching)
                        self._active_gradient_choice[light_id] = chosen
                        await self._hass.services.async_call(
                            SELECT_DOMAIN,
                            SERVICE_SELECT_OPTION,
                            {ATTR_ENTITY_ID: select_id, ATTR_OPTION: chosen},
                            context=context,
                        )
                    gradient_used = True

        payload = build_turn_on_payload(
            self._hass,
            light_id,
            target,
            is_gradient_active=gradient_used,
        )
        _LOGGER.debug("Applying light %s: %s", light_id, payload)
        await self._hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_ON,
            payload,
            context=context,
        )

    async def _call_turn_off(
        self,
        light_id: str,
        *,
        transition: float | None,
        context: Context,
    ) -> None:
        payload: dict[str, Any] = {ATTR_ENTITY_ID: light_id}
        if (
            transition is not None
            and transition >= 0
            and not is_onoff_only_light(self._hass, light_id)
        ):
            payload[ATTR_TRANSITION] = transition

        await self._hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_OFF,
            payload,
            context=context,
        )
