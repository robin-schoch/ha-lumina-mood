"""The Lumina Mood integration."""

from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .const import (
    DEFAULT_SNOOZE_MINUTES,
    DOMAIN,
    MOODS_LIST,
    SERVICE_RECALIBRATE,
    SERVICE_RESUME_AUTO,
    SERVICE_SET_MOOD,
    SERVICE_SNOOZE,
)
from .controller import RoomController
from .light_engine import LightArbitrator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type LuminaConfigEntry = ConfigEntry[RoomController]

ATTR_ENTRY_ID = "entry_id"
ATTR_DEVICE_ID = "device_id"
ATTR_MOOD = "mood"
ATTR_MINUTES = "minutes"

SERVICE_TARGET_SCHEMA = {
    vol.Optional(ATTR_ENTRY_ID): cv.string,
    vol.Optional(ATTR_DEVICE_ID): cv.string,
}

SET_MOOD_SCHEMA = vol.Schema(
    {
        **SERVICE_TARGET_SCHEMA,
        vol.Required(ATTR_MOOD): vol.In(MOODS_LIST),
    }
)

SNOOZE_SCHEMA = vol.Schema(
    {
        **SERVICE_TARGET_SCHEMA,
        vol.Optional(ATTR_MINUTES, default=DEFAULT_SNOOZE_MINUTES): vol.All(
            vol.Coerce(float), vol.Range(min=1, max=1440)
        ),
    }
)

EMPTY_TARGET_SCHEMA = vol.Schema(SERVICE_TARGET_SCHEMA)


def _get_domain_store(hass: HomeAssistant) -> dict:
    store = hass.data.setdefault(DOMAIN, {})
    if "arbitrator" not in store:
        store["arbitrator"] = LightArbitrator()
    if "controllers" not in store:
        store["controllers"] = {}
    return store


def _resolve_target_controllers(
    hass: HomeAssistant, call: ServiceCall
) -> list[RoomController]:
    """Resolve controllers targeted by entry_id, device_id, or all if omitted."""
    controllers: dict[str, RoomController] = _get_domain_store(hass)["controllers"]

    entry_id = call.data.get(ATTR_ENTRY_ID)
    if entry_id and entry_id in controllers:
        return [controllers[entry_id]]

    device_id = call.data.get(ATTR_DEVICE_ID)
    if device_id:
        dev_reg = dr.async_get(hass)
        device = dev_reg.async_get(device_id)
        if device:
            matched = [
                controllers[cid]
                for cid in device.config_entries
                if cid in controllers
            ]
            if matched:
                return matched

    return list(controllers.values())


def _async_register_services(hass: HomeAssistant) -> None:
    """Register Lumina Mood domain services once."""
    if hass.services.has_service(DOMAIN, SERVICE_SET_MOOD):
        return

    async def _handle_set_mood(call: ServiceCall) -> None:
        mood = call.data[ATTR_MOOD]
        for controller in _resolve_target_controllers(hass, call):
            await controller.async_set_mood(mood)

    async def _handle_snooze(call: ServiceCall) -> None:
        minutes = call.data[ATTR_MINUTES]
        for controller in _resolve_target_controllers(hass, call):
            await controller.async_snooze(minutes=minutes)

    async def _handle_resume_auto(call: ServiceCall) -> None:
        for controller in _resolve_target_controllers(hass, call):
            await controller.async_resume_auto()

    async def _handle_recalibrate(call: ServiceCall) -> None:
        for controller in _resolve_target_controllers(hass, call):
            await controller.async_recalibrate()

    hass.services.async_register(
        DOMAIN, SERVICE_SET_MOOD, _handle_set_mood, schema=SET_MOOD_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SNOOZE, _handle_snooze, schema=SNOOZE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RESUME_AUTO, _handle_resume_auto, schema=EMPTY_TARGET_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RECALIBRATE, _handle_recalibrate, schema=EMPTY_TARGET_SCHEMA
    )


async def async_setup_entry(hass: HomeAssistant, entry: LuminaConfigEntry) -> bool:
    """Set up Lumina Mood from a config entry."""
    store = _get_domain_store(hass)
    arbitrator: LightArbitrator = store["arbitrator"]

    controller = RoomController(hass, entry, arbitrator)
    await controller.async_start()

    entry.runtime_data = controller
    store["controllers"][entry.entry_id] = controller

    _async_register_services(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LuminaConfigEntry) -> bool:
    """Unload a Lumina Mood config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        controller: RoomController = entry.runtime_data
        await controller.async_stop()
        store = hass.data.get(DOMAIN, {})
        controllers = store.get("controllers", {})
        controllers.pop(entry.entry_id, None)
        if not controllers:
            for service in (
                SERVICE_SET_MOOD,
                SERVICE_SNOOZE,
                SERVICE_RESUME_AUTO,
                SERVICE_RECALIBRATE,
            ):
                if hass.services.has_service(DOMAIN, service):
                    hass.services.async_remove(DOMAIN, service)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: LuminaConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
