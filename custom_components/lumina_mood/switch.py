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
from .entity import LuminaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood switches."""
    controller = entry.runtime_data
    async_add_entities(
        [
            AutomationSwitch(controller),
            RoomLightsSwitch(controller),
            DaylightControlSwitch(controller),
            DaylightHarvestingSwitch(controller),
            AutoMovieSwitch(controller),
            DoorEntrySwitch(controller),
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
        """Restore previous state, defaulting to ON on first install."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            await self._controller.async_set_automation_enabled(False)
        elif last_state is not None and last_state.state == STATE_ON:
            await self._controller.async_set_automation_enabled(True)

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
        """Restore previous state, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            await self._controller.async_set_daylight_control_enabled(False)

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
        """Restore previous state, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            await self._controller.async_set_daylight_harvesting_enabled(False)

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
        """Restore previous state, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            await self._controller.async_set_auto_movie_enabled(False)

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
        """Restore previous state, defaulting to ON."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_OFF:
            await self._controller.async_set_door_entry_enabled(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable door entry trigger."""
        await self._controller.async_set_door_entry_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable door entry trigger."""
        await self._controller.async_set_door_entry_enabled(False)
