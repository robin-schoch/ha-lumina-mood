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
            ManagedLightsSensor(controller),
            ActiveSensorsSensor(controller),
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


class ManagedLightsSensor(LuminaEntity, SensorEntity):
    """Shows which lights Lumina Mood selected and how each was classified."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "managed_lights")

    @property
    def native_value(self) -> str:
        """Return concise summary of selected lights by role."""
        dev = self._controller.devices
        total = len(dev.all_lights)
        if total == 0:
            return "None"
        parts: list[str] = []
        if dev.primary_lights:
            parts.append(f"{len(dev.primary_lights)} primary")
        if dev.secondary_lights:
            parts.append(f"{len(dev.secondary_lights)} secondary")
        if dev.accent_lights:
            parts.append(f"{len(dev.accent_lights)} accent")
        noun = "light" if total == 1 else "lights"
        return f"{total} {noun} ({', '.join(parts)})"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose every selected light entity_id and its classification reason."""
        dev = self._controller.devices
        return {
            "total": len(dev.all_lights),
            "primary_lights": list(dev.primary_lights),
            "secondary_lights": list(dev.secondary_lights),
            "accent_lights": list(dev.accent_lights),
            "excluded_lights": list(dev.excluded_lights),
            "classification": dict(dev.light_reasons),
        }


class ActiveSensorsSensor(LuminaEntity, SensorEntity):
    """Shows all occupancy, door entry, illuminance, TV, and weather sensors in use."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize sensor."""
        super().__init__(controller, "active_sensors")

    @property
    def native_value(self) -> str:
        """Return concise summary of active input sensors."""
        dev = self._controller.devices
        parts: list[str] = []
        if dev.occupancy_sensors:
            parts.append(f"{len(dev.occupancy_sensors)} occupancy")
        if dev.door_sensors:
            parts.append(f"{len(dev.door_sensors)} door")
        if dev.illuminance_sensors:
            parts.append(f"{len(dev.illuminance_sensors)} lux")
        if dev.media_players:
            parts.append(f"{len(dev.media_players)} TV")
        if dev.weather_entity:
            parts.append("weather")
        return ", ".join(parts) if parts else "None"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose every sensor entity_id used by this room controller."""
        dev = self._controller.devices
        return {
            "area_ids": list(self._controller.area_ids),
            "occupancy_sensors": list(dev.occupancy_sensors),
            "door_sensors": list(dev.door_sensors),
            "illuminance_sensors": list(dev.illuminance_sensors),
            "media_players": list(dev.media_players),
            "weather_entity": dev.weather_entity,
        }
