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
        """Expose every selected light entity_id, live state, and classification reason."""
        dev = self._controller.devices
        hass = self._controller.hass

        lights_detail: list[dict[str, Any]] = []
        summary_lines: list[str] = []
        role_groups = (
            ("primary", dev.primary_lights),
            ("secondary", dev.secondary_lights),
            ("accent", dev.accent_lights),
        )
        for role, group in role_groups:
            for eid in group:
                st = hass.states.get(eid)
                state_str = st.state if st is not None else "missing"
                name = (
                    st.attributes.get("friendly_name", eid) if st is not None else eid
                )
                brightness = st.attributes.get("brightness") if st is not None else None
                brightness_pct = (
                    round(brightness * 100 / 255)
                    if isinstance(brightness, (int, float))
                    else None
                )
                kelvin = (
                    st.attributes.get("color_temp_kelvin") if st is not None else None
                )
                reason = dev.light_reasons.get(eid, role)

                entry: dict[str, Any] = {
                    "entity_id": eid,
                    "name": name,
                    "role": role,
                    "reason": reason,
                    "state": state_str,
                    "available": state_str not in ("unavailable", "unknown", "missing"),
                }
                if brightness_pct is not None:
                    entry["brightness_pct"] = brightness_pct
                if kelvin is not None:
                    entry["color_temp_kelvin"] = kelvin
                lights_detail.append(entry)

                state_label = (
                    f"{state_str} {brightness_pct}%"
                    if state_str == "on" and brightness_pct is not None
                    else state_str
                )
                summary_lines.append(f"{eid} [{role} | {state_label}] — {name}")

        return {
            "total": len(dev.all_lights),
            "lights": lights_detail,
            "summary": summary_lines,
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
        """Expose every sensor entity_id, friendly name, kind, and live state."""
        dev = self._controller.devices
        hass = self._controller.hass

        sensors_detail: list[dict[str, Any]] = []
        summary_lines: list[str] = []

        sensor_groups: list[tuple[str, tuple[str, ...]]] = [
            ("occupancy", dev.occupancy_sensors),
            ("door", dev.door_sensors),
            ("illuminance", dev.illuminance_sensors),
            ("media_player", dev.media_players),
        ]
        if dev.weather_entity:
            sensor_groups.append(("weather", (dev.weather_entity,)))

        for kind, group in sensor_groups:
            for eid in group:
                st = hass.states.get(eid)
                raw_state = st.state if st is not None else "missing"
                name = (
                    st.attributes.get("friendly_name", eid) if st is not None else eid
                )
                unit = (
                    st.attributes.get("unit_of_measurement") if st is not None else None
                )
                display_state = (
                    f"{raw_state} {unit}"
                    if unit and raw_state not in ("unavailable", "unknown", "missing")
                    else raw_state
                )
                if kind == "weather" and st is not None:
                    clouds = st.attributes.get("cloud_coverage")
                    if clouds is not None:
                        display_state = f"{raw_state} ({clouds}% clouds)"

                sensors_detail.append(
                    {
                        "entity_id": eid,
                        "name": name,
                        "kind": kind,
                        "state": display_state,
                        "available": raw_state
                        not in ("unavailable", "unknown", "missing"),
                    }
                )
                summary_lines.append(f"{eid} [{kind} | {display_state}] — {name}")

        return {
            "total": len(sensors_detail),
            "sensors": sensors_detail,
            "summary": summary_lines,
            "area_ids": list(self._controller.area_ids),
            "occupancy_sensors": list(dev.occupancy_sensors),
            "door_sensors": list(dev.door_sensors),
            "illuminance_sensors": list(dev.illuminance_sensors),
            "media_players": list(dev.media_players),
            "weather_entity": dev.weather_entity,
        }
