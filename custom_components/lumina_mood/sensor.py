"""Sensor platform for Lumina Mood diagnostics and natural daylight telemetry."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import LIGHT_LUX, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LuminaConfigEntry
from .const import (
    STATE_COOLDOWN,
    STATE_MANUAL_OVERRIDE,
    STATE_OFF,
    STATE_ON,
    STATE_SNOOZED,
    STATE_SUPPRESSED_DAYLIGHT,
)
from .controller import RoomController
from .entity import LuminaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood diagnostic sensors."""
    controller = entry.runtime_data
    async_add_entities(
        [
            LightingStateSensor(controller),
            EffectiveNaturalLuxSensor(controller),
            DaylightFactorSensor(controller),
            DecisionReasonSensor(controller),
            LearnedLightContributionSensor(controller),
        ]
    )


class LightingStateSensor(LuminaEntity, SensorEntity):
    """Current lighting state machine status for the room."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "lighting_state")
        self._attr_options = [
            STATE_OFF,
            STATE_ON,
            STATE_COOLDOWN,
            STATE_SUPPRESSED_DAYLIGHT,
            STATE_MANUAL_OVERRIDE,
            STATE_SNOOZED,
        ]

    @property
    def native_value(self) -> str:
        """Return current room lighting state."""
        return self._controller.room_state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose complete diagnostic telemetry on the primary status sensor."""
        return self._controller.diagnostic_attributes


class EffectiveNaturalLuxSensor(LuminaEntity, SensorEntity):
    """Smoothed natural ambient lux with artificial light self-illumination subtracted."""

    _attr_device_class = SensorDeviceClass.ILLUMINANCE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = LIGHT_LUX
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "natural_lux")

    @property
    def native_value(self) -> float | None:
        """Return smoothed natural ambient lux."""
        return self._controller.daylight_snapshot.smoothed_natural_lux


class DaylightFactorSensor(LuminaEntity, SensorEntity):
    """Fused natural daylight factor (0-100%) combining natural lux, sun, and sky."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "daylight_factor")

    @property
    def native_value(self) -> float:
        """Return daylight factor percentage."""
        return round(self._controller.daylight_snapshot.daylight_factor * 100.0, 1)


class DecisionReasonSensor(LuminaEntity, SensorEntity):
    """Human-readable explanation for the current daylight engine decision."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "decision_reason")

    @property
    def native_value(self) -> str:
        """Return current daylight decision reason."""
        return self._controller.daylight_snapshot.reason


class LearnedLightContributionSensor(LuminaEntity, SensorEntity):
    """Auto-calibrated indoor lux contributed by the room's own lights at full brightness."""

    _attr_device_class = SensorDeviceClass.ILLUMINANCE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = LIGHT_LUX
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "learned_light_lux")

    @property
    def native_value(self) -> float:
        """Return learned full-brightness indoor light contribution in lux."""
        return self._controller.daylight_snapshot.estimated_light_lux
