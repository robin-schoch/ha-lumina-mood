"""Select platform for Lumina Mood."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LuminaConfigEntry
from .const import MOOD_AUTO
from .controller import RoomController
from .entity import LuminaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood select entities."""
    async_add_entities([MoodSelect(entry.runtime_data)])


class MoodSelect(LuminaEntity, SelectEntity, RestoreEntity):
    """Select active lighting mood (defaults to circadian `auto`)."""

    def __init__(self, controller: RoomController) -> None:
        """Initialize the mood select entity."""
        super().__init__(controller, "mood")

    @property
    def options(self) -> list[str]:
        """Return available moods."""
        return self._controller.available_moods

    @property
    def current_option(self) -> str:
        """Return the currently selected mood."""
        return self._controller.mood

    async def async_added_to_hass(self) -> None:
        """Restore last selected mood, defaulting to `auto`."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in self.options:
            await self._controller.async_set_mood(last_state.state)
        else:
            await self._controller.async_set_mood(MOOD_AUTO)

    async def async_select_option(self, option: str) -> None:
        """Change active mood."""
        await self._controller.async_set_mood(option)
