"""Shared base entity for Lumina Mood platforms."""

from __future__ import annotations

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, VERSION
from .controller import RoomController
from .hub import HubController


class LuminaEntity(Entity):
    """Base entity attached to a Lumina Mood room device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, controller: RoomController, key: str) -> None:
        """Initialize the Lumina entity."""
        self._controller = controller
        self._attr_unique_id = f"{controller.entry_id}_{key}"
        self._attr_translation_key = key
        self._unsub_listener: CALLBACK_TYPE | None = None

    @property
    def device_info(self) -> DeviceInfo:
        """Return device metadata linking all room entities to one HA device."""
        info = DeviceInfo(
            identifiers={(DOMAIN, self._controller.entry_id)},
            name=f"{self._controller.room_name} Lumina",
            manufacturer="Lumina Mood",
            model="Adaptive Room Lighting Controller",
            sw_version=VERSION,
        )
        # Only set suggested_area for single-area rooms so HA does not auto-create
        # a synthetic Area name for multi-area open-plan spaces (e.g. "Kitchen & Dining").
        if len(self._controller.area_ids) == 1:
            info["suggested_area"] = self._controller.room_name
        return info

    @property
    def available(self) -> bool:
        """Return True while the controller is loaded."""
        return True

    async def async_added_to_hass(self) -> None:
        """Subscribe to controller updates."""
        await super().async_added_to_hass()
        self._unsub_listener = self._controller.add_listener(self._handle_update)

    async def async_will_remove_from_hass(self) -> None:
        """Unsubscribe from controller updates."""
        if self._unsub_listener is not None:
            self._unsub_listener()
            self._unsub_listener = None
        await super().async_will_remove_from_hass()

    @callback
    def _handle_update(self) -> None:
        """Write updated state to Home Assistant if entity is registered."""
        if self.hass is not None and self.entity_id is not None:
            self.async_write_ha_state()


class LuminaHubEntity(Entity):
    """Base entity attached to the Central Home Controller (`Lumina Home`) device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: HubController, key: str) -> None:
        """Initialize the Central Home Controller entity."""
        self._hub = hub
        self._attr_unique_id = f"{hub.entry_id}_{key}"
        self._attr_translation_key = key
        self._unsub_listener: CALLBACK_TYPE | None = None

    @property
    def device_info(self) -> DeviceInfo:
        """Return device metadata linking all central controls to one HA device."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._hub.entry_id)},
            name=self._hub.hub_name,
            manufacturer="Lumina Mood",
            model="Central Home Lighting Controller",
            sw_version=VERSION,
        )

    @property
    def available(self) -> bool:
        """Return True while the central hub controller is loaded."""
        return True

    async def async_added_to_hass(self) -> None:
        """Subscribe to central hub updates."""
        await super().async_added_to_hass()
        self._unsub_listener = self._hub.add_listener(self._handle_update)

    async def async_will_remove_from_hass(self) -> None:
        """Unsubscribe from central hub updates."""
        if self._unsub_listener is not None:
            self._unsub_listener()
            self._unsub_listener = None
        await super().async_will_remove_from_hass()

    @callback
    def _handle_update(self) -> None:
        """Write updated state to Home Assistant if entity is registered."""
        if self.hass is not None and self.entity_id is not None:
            self.async_write_ha_state()
