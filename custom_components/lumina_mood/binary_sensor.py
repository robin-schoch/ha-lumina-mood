"""Binary sensor platform for Lumina Mood diagnostics."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LuminaConfigEntry
from .controller import RoomController
from .entity import LuminaEntity, LuminaHubEntity
from .hub import HubController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lumina Mood binary sensors."""
    runtime = entry.runtime_data
    if isinstance(runtime, HubController):
        async_add_entities([HubAnyOccupiedBinarySensor(runtime)])
        return

    controller: RoomController = runtime
    async_add_entities(
        [
            OccupiedBinarySensor(controller),
            CooldownBinarySensor(controller),
            DaylightSufficientBinarySensor(controller),
            ManualOverrideBinarySensor(controller),
            SnoozedBinarySensor(controller),
        ]
    )


class OccupiedBinarySensor(LuminaEntity, BinarySensorEntity):
    """Whether any room occupancy/motion/presence sensor is active."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize binary sensor."""
        super().__init__(controller, "occupied")

    @property
    def is_on(self) -> bool:
        """Return True if room is occupied."""
        return self._controller.is_occupied


class CooldownBinarySensor(LuminaEntity, BinarySensorEntity):
    """Whether the room is currently in its dimmed cooldown phase."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize binary sensor."""
        super().__init__(controller, "cooldown")

    @property
    def is_on(self) -> bool:
        """Return True if room is cooling down."""
        return self._controller.is_cooldown


class DaylightSufficientBinarySensor(LuminaEntity, BinarySensorEntity):
    """Whether natural daylight is sufficient to suppress artificial lighting."""

    _attr_device_class = BinarySensorDeviceClass.LIGHT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize binary sensor."""
        super().__init__(controller, "daylight_sufficient")

    @property
    def is_on(self) -> bool:
        """Return True if natural daylight is sufficient."""
        return self._controller.daylight_snapshot.sufficient


class ManualOverrideBinarySensor(LuminaEntity, BinarySensorEntity):
    """Whether a human manual adjustment is currently being respected."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize binary sensor."""
        super().__init__(controller, "manual_override")

    @property
    def is_on(self) -> bool:
        """Return True if manual override is active."""
        return self._controller.is_manual_override


class SnoozedBinarySensor(LuminaEntity, BinarySensorEntity):
    """Whether automatic lighting is temporarily snoozed."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: RoomController) -> None:
        """Initialize binary sensor."""
        super().__init__(controller, "snoozed")

    @property
    def is_on(self) -> bool:
        """Return True if snoozed."""
        return self._controller.is_snoozed


class HubAnyOccupiedBinarySensor(LuminaHubEntity, BinarySensorEntity):
    """Whether any Lumina Mood room in the home is currently occupied."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: HubController) -> None:
        """Initialize binary sensor."""
        super().__init__(hub, "any_room_occupied")

    @property
    def is_on(self) -> bool:
        """Return True if at least one managed room is occupied."""
        return self._hub.any_room_occupied
