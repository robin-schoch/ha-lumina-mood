"""Button platform for Lumina Mood."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LuminaConfigEntry
from .const import DEFAULT_SNOOZE_MINUTES
from .controller import RoomController
from .entity import LuminaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood buttons."""
    controller = entry.runtime_data
    async_add_entities(
        [
            ToggleLightsButton(controller),
            PreviousMoodButton(controller),
            SnoozeOneHourButton(controller),
            ResumeAutoButton(controller),
            RecalibrateLightOffsetButton(controller),
        ]
    )


class ToggleLightsButton(LuminaEntity, ButtonEntity):
    """Toggle room lighting on/off."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize button."""
        super().__init__(controller, "toggle_lights")

    async def async_press(self) -> None:
        """Handle button press."""
        await self._controller.async_toggle_lights()


class PreviousMoodButton(LuminaEntity, ButtonEntity):
    """Revert to the previously active mood."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize button."""
        super().__init__(controller, "previous_mood")

    async def async_press(self) -> None:
        """Handle button press."""
        await self._controller.async_previous_mood()


class SnoozeOneHourButton(LuminaEntity, ButtonEntity):
    """Turn off lights and suppress automation for 1 hour."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize button."""
        super().__init__(controller, "snooze_one_hour")

    async def async_press(self) -> None:
        """Handle button press."""
        await self._controller.async_snooze(minutes=DEFAULT_SNOOZE_MINUTES)


class ResumeAutoButton(LuminaEntity, ButtonEntity):
    """Clear manual override or snooze and resume automatic lighting immediately."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize button."""
        super().__init__(controller, "resume_auto")

    async def async_press(self) -> None:
        """Handle button press."""
        await self._controller.async_resume_auto()


class RecalibrateLightOffsetButton(LuminaEntity, ButtonEntity):
    """Reset the auto-learned artificial light lux offset."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller: RoomController) -> None:
        """Initialize button."""
        super().__init__(controller, "recalibrate_light_offset")

    async def async_press(self) -> None:
        """Handle button press."""
        await self._controller.async_recalibrate()
