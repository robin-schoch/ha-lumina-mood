"""Switch platform for Lumina Mood."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LuminaConfigEntry
from .controller import RoomController
from .entity import LuminaEntity, LuminaHubEntity
from .hub import HubController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood switches."""
    runtime = entry.runtime_data
    if isinstance(runtime, HubController):
        async_add_entities(
            [
                HubNightModeSwitch(runtime),
                HubFakerModeSwitch(runtime),
                HubEmergencyModeSwitch(runtime),
                HubAllLightsSwitch(runtime),
                HubAllAutomationSwitch(runtime),
            ]
        )
        return

    controller: RoomController = runtime
    async_add_entities(
        [
            AutomationSwitch(controller),
            RoomLightsSwitch(controller),
            DaylightControlSwitch(controller),
            DaylightHarvestingSwitch(controller),
            AutoMovieSwitch(controller),
            DoorEntrySwitch(controller),
            NightLockSwitch(controller),
        ]
    )


class AutomationSwitch(LuminaEntity, SwitchEntity, RestoreEntity):
    """Master automation toggle for the room (defaults ON for zero-click setup)."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "automation")

    @property
    def is_on(self) -> bool:
        """Return True if room automation is enabled."""
        return self._controller.automation_enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous state silently, defaulting to ON on first install."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            self._controller.restore_automation_enabled(False)
        elif last_state is not None and last_state.state == STATE_ON:
            self._controller.restore_automation_enabled(True)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable room automation."""
        await self._controller.async_set_automation_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable room automation."""
        await self._controller.async_set_automation_enabled(False)


class RoomLightsSwitch(LuminaEntity, SwitchEntity):
    """Direct on/off switch for the room's active mood lighting."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "room_lights")

    @property
    def is_on(self) -> bool:
        """Return True when room lights are on or in cooldown."""
        return self._controller.is_lights_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on room lights with current mood."""
        await self._controller.async_manual_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off room lights."""
        await self._controller.async_manual_turn_off()


class DaylightControlSwitch(LuminaEntity, SwitchEntity, RestoreEntity):
    """Enable weather-immune daylight suppression (defaults ON)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "daylight_control")

    @property
    def is_on(self) -> bool:
        """Return True when daylight suppression is enabled."""
        return self._controller.daylight_control_enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous state silently, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            self._controller.restore_daylight_control_enabled(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable daylight suppression."""
        await self._controller.async_set_daylight_control_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable daylight suppression."""
        await self._controller.async_set_daylight_control_enabled(False)


class DaylightHarvestingSwitch(LuminaEntity, SwitchEntity, RestoreEntity):
    """Smoothly dim lights in overcast twilight instead of harsh binary switching (defaults ON)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "daylight_harvesting")

    @property
    def is_on(self) -> bool:
        """Return True when daylight harvesting is enabled."""
        return self._controller.daylight_harvesting_enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous state silently, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            self._controller.restore_daylight_harvesting_enabled(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable daylight harvesting."""
        await self._controller.async_set_daylight_harvesting_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable daylight harvesting."""
        await self._controller.async_set_daylight_harvesting_enabled(False)


class AutoMovieSwitch(LuminaEntity, SwitchEntity, RestoreEntity):
    """Automatically switch to Movie mood when a room TV plays after dusk."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "auto_movie")

    @property
    def is_on(self) -> bool:
        """Return True when auto movie mode is enabled."""
        return self._controller.auto_movie_enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous state silently, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            self._controller.restore_auto_movie_enabled(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable auto movie mode."""
        await self._controller.async_set_auto_movie_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable auto movie mode."""
        await self._controller.async_set_auto_movie_enabled(False)


class DoorEntrySwitch(LuminaEntity, SwitchEntity, RestoreEntity):
    """Turn lights on immediately when a room door opens (entry-only trigger)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "door_entry")

    @property
    def is_on(self) -> bool:
        """Return True when door entry trigger is enabled."""
        return self._controller.door_entry_enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous state silently, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            self._controller.restore_door_entry_enabled(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable door entry trigger."""
        await self._controller.async_set_door_entry_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable door entry trigger."""
        await self._controller.async_set_door_entry_enabled(False)


class NightLockSwitch(LuminaEntity, SwitchEntity, RestoreEntity):
    """Protect room from whole-home Night Mode / Home Mood / All Lights exits."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller: RoomController) -> None:
        """Initialize the switch."""
        super().__init__(controller, "night_lock")

    @property
    def is_on(self) -> bool:
        """Return True when Night Lock is enabled (via switch or Area label)."""
        return self._controller.night_lock_enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous Night Lock state silently, defaulting to OFF."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_ON:
            self._controller.restore_night_lock_enabled(True)
        elif last_state is not None and last_state.state == STATE_OFF:
            self._controller.restore_night_lock_enabled(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable Night Lock protection for this room."""
        await self._controller.async_set_night_lock_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable Night Lock protection for this room."""
        await self._controller.async_set_night_lock_enabled(False)


class HubNightModeSwitch(LuminaHubEntity, SwitchEntity, RestoreEntity):
    """Whole-apartment Night Mode toggle (saves and restores every room's mood)."""

    def __init__(self, hub: HubController) -> None:
        """Initialize Night Mode switch."""
        super().__init__(hub, "night_mode")

    @property
    def is_on(self) -> bool:
        """Return True when whole-home Night Mode is active."""
        return self._hub.night_mode

    async def async_added_to_hass(self) -> None:
        """Restore previous Night Mode state silently on HA boot."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_ON:
            self._hub.restore_night_mode(True)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch every Lumina room to Night Mode."""
        await self._hub.async_set_night_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Restore every Lumina room to its pre-night mood."""
        await self._hub.async_set_night_mode(False)


class HubFakerModeSwitch(LuminaHubEntity, SwitchEntity, RestoreEntity):
    """Whole-home Faker Mode (presence simulation / burglar deterrent)."""

    def __init__(self, hub: HubController) -> None:
        """Initialize Faker Mode switch."""
        super().__init__(hub, "faker_mode")

    @property
    def is_on(self) -> bool:
        """Return True while Faker Mode is active."""
        return self._hub.faker_mode

    async def async_added_to_hass(self) -> None:
        """Restore previous Faker Mode state on HA boot (e.g. during vacation)."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_ON:
            self._hub.restore_faker_mode(True)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Activate Faker Mode across eligible Lumina rooms."""
        await self._hub.async_set_faker_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Deactivate Faker Mode and resume normal room control."""
        await self._hub.async_set_faker_mode(False)


class HubEmergencyModeSwitch(LuminaHubEntity, SwitchEntity):
    """Turn ALL lights everywhere to 100% / 5000K white immediately."""

    def __init__(self, hub: HubController) -> None:
        """Initialize Emergency Mode switch."""
        super().__init__(hub, "emergency_mode")

    @property
    def is_on(self) -> bool:
        """Return True while Emergency Mode is active."""
        return self._hub.emergency_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Activate full-brightness Emergency Mode across the entire home."""
        await self._hub.async_set_emergency_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Deactivate Emergency Mode and restore normal room lighting."""
        await self._hub.async_set_emergency_mode(False)


class HubAllLightsSwitch(LuminaHubEntity, SwitchEntity):
    """Master switch to turn all Lumina room lights ON or OFF at once."""

    def __init__(self, hub: HubController) -> None:
        """Initialize All Lights switch."""
        super().__init__(hub, "all_lights")

    @property
    def is_on(self) -> bool:
        """Return True if any Lumina room currently has active lights."""
        return self._hub.any_lights_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on lights across all Lumina rooms."""
        await self._hub.async_set_all_lights(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off lights across all Lumina rooms."""
        await self._hub.async_set_all_lights(False)


class HubAllAutomationSwitch(LuminaHubEntity, SwitchEntity):
    """Master switch to enable or pause automation across all Lumina rooms."""

    def __init__(self, hub: HubController) -> None:
        """Initialize All Automation switch."""
        super().__init__(hub, "all_automation")

    @property
    def is_on(self) -> bool:
        """Return True if any Lumina room has automation enabled."""
        return self._hub.any_automation_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable automation across all Lumina rooms."""
        await self._hub.async_set_all_automation(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause automation across all Lumina rooms."""
        await self._hub.async_set_all_automation(False)
