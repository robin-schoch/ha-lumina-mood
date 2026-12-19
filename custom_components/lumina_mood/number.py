"""Number platform for Lumina Mood optional fine-tuning parameters."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import (
    LIGHT_LUX,
    EntityCategory,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LuminaConfigEntry
from .controller import RoomController
from .entity import LuminaEntity
from .hub import HubController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood configuration numbers."""
    runtime = entry.runtime_data
    if isinstance(runtime, HubController):
        return
    controller: RoomController = runtime
    async_add_entities(
        [
            OccupancyHoldNumber(controller),
            CooldownDurationNumber(controller),
            DarkThresholdNumber(controller),
            BrightThresholdNumber(controller),
            MinOnDwellNumber(controller),
        ]
    )


class BaseLuminaNumber(LuminaEntity, NumberEntity, RestoreEntity):
    """Base configuration number with safe float state restoration."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    async def _async_restore_float(self) -> float | None:
        last_state = await self.async_get_last_state()
        if last_state is None:
            return None
        try:
            return float(last_state.state)
        except (TypeError, ValueError):
            return None


class OccupancyHoldNumber(BaseLuminaNumber):
    """Seconds to hold full light after occupancy clears before dimming."""

    _attr_native_min_value = 0
    _attr_native_max_value = 1800
    _attr_native_step = 10
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    def __init__(self, controller: RoomController) -> None:
        """Initialize number."""
        super().__init__(controller, "occupancy_hold")

    @property
    def native_value(self) -> float:
        """Return current value."""
        return self._controller.occupancy_hold_seconds

    async def async_added_to_hass(self) -> None:
        """Restore persisted value silently."""
        await super().async_added_to_hass()
        val = await self._async_restore_float()
        if val is not None:
            self._controller.restore_occupancy_hold_seconds(val)

    async def async_set_native_value(self, value: float) -> None:
        """Update occupancy hold duration."""
        self._controller.set_occupancy_hold_seconds(value)


class CooldownDurationNumber(BaseLuminaNumber):
    """Seconds to keep lights dimmed as a gentle warning before turning off."""

    _attr_native_min_value = 0
    _attr_native_max_value = 600
    _attr_native_step = 5
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    def __init__(self, controller: RoomController) -> None:
        """Initialize number."""
        super().__init__(controller, "cooldown_duration")

    @property
    def native_value(self) -> float:
        """Return current value."""
        return self._controller.cooldown_seconds

    async def async_added_to_hass(self) -> None:
        """Restore persisted value silently."""
        await super().async_added_to_hass()
        val = await self._async_restore_float()
        if val is not None:
            self._controller.restore_cooldown_seconds(val)

    async def async_set_native_value(self, value: float) -> None:
        """Update cooldown duration."""
        self._controller.set_cooldown_seconds(value)


class DarkThresholdNumber(BaseLuminaNumber):
    """Natural ambient lux below which artificial lights turn on."""

    _attr_native_min_value = 5
    _attr_native_max_value = 400
    _attr_native_step = 5
    _attr_native_unit_of_measurement = LIGHT_LUX

    def __init__(self, controller: RoomController) -> None:
        """Initialize number."""
        super().__init__(controller, "dark_threshold")

    @property
    def native_value(self) -> float:
        """Return current value."""
        return self._controller.dark_threshold_lux

    async def async_added_to_hass(self) -> None:
        """Restore persisted value silently."""
        await super().async_added_to_hass()
        val = await self._async_restore_float()
        if val is not None:
            self._controller.restore_dark_threshold_lux(val)

    async def async_set_native_value(self, value: float) -> None:
        """Update dark threshold."""
        await self._controller.async_set_dark_threshold_lux(value)


class BrightThresholdNumber(BaseLuminaNumber):
    """Natural ambient lux above which daylight suppresses artificial lights."""

    _attr_native_min_value = 30
    _attr_native_max_value = 1000
    _attr_native_step = 10
    _attr_native_unit_of_measurement = LIGHT_LUX

    def __init__(self, controller: RoomController) -> None:
        """Initialize number."""
        super().__init__(controller, "bright_threshold")

    @property
    def native_value(self) -> float:
        """Return current value."""
        return self._controller.bright_threshold_lux

    async def async_added_to_hass(self) -> None:
        """Restore persisted value silently."""
        await super().async_added_to_hass()
        val = await self._async_restore_float()
        if val is not None:
            self._controller.restore_bright_threshold_lux(val)

    async def async_set_native_value(self, value: float) -> None:
        """Update bright threshold."""
        await self._controller.async_set_bright_threshold_lux(value)


class MinOnDwellNumber(BaseLuminaNumber):
    """Minimum minutes lights stay on during variable weather to prevent flapping."""

    _attr_native_min_value = 0
    _attr_native_max_value = 60
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, controller: RoomController) -> None:
        """Initialize number."""
        super().__init__(controller, "min_on_dwell")

    @property
    def native_value(self) -> float:
        """Return current value."""
        return self._controller.min_on_dwell_minutes

    async def async_added_to_hass(self) -> None:
        """Restore persisted value silently."""
        await super().async_added_to_hass()
        val = await self._async_restore_float()
        if val is not None:
            self._controller.restore_min_on_dwell_minutes(val)

    async def async_set_native_value(self, value: float) -> None:
        """Update minimum on dwell time."""
        await self._controller.async_set_min_on_dwell_minutes(value)
