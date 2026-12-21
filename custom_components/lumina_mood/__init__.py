"""The Lumina Mood integration."""

from __future__ import annotations

import asyncio
import logging

import voluptuous as vol
from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import discovery_flow

from .const import (
    CONF_ENTRY_TYPE,
    DEFAULT_SNOOZE_MINUTES,
    DOMAIN,
    ENTRY_TYPE_HUB,
    HUB_UNIQUE_ID,
    MOOD_AUTO,
    MOOD_NIGHT,
    MOODS_LIST,
    SERVICE_RECALIBRATE,
    SERVICE_RESUME_AUTO,
    SERVICE_SET_EMERGENCY,
    SERVICE_SET_FAKER_MODE,
    SERVICE_SET_MOOD,
    SERVICE_SET_NIGHT_MODE,
    SERVICE_SNOOZE,
)
from .controller import RoomController
from .frontend import async_register_frontend
from .hub import HubController
from .light_engine import LightArbitrator

_LOGGER = logging.getLogger(__name__)

ROOM_PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

HUB_PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

PLATFORMS = ROOM_PLATFORMS

type LuminaConfigEntry = ConfigEntry[RoomController | HubController]

ATTR_ENTRY_ID = "entry_id"
ATTR_DEVICE_ID = "device_id"
ATTR_MOOD = "mood"
ATTR_MINUTES = "minutes"
ATTR_ENABLED = "enabled"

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

ENABLED_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENABLED): cv.boolean,
    }
)

ALL_SERVICES: tuple[str, ...] = (
    SERVICE_SET_MOOD,
    SERVICE_SNOOZE,
    SERVICE_RESUME_AUTO,
    SERVICE_RECALIBRATE,
    SERVICE_SET_NIGHT_MODE,
    SERVICE_SET_EMERGENCY,
    SERVICE_SET_FAKER_MODE,
)


def _get_domain_store(hass: HomeAssistant) -> dict:
    store = hass.data.setdefault(DOMAIN, {})
    if "arbitrator" not in store:
        store["arbitrator"] = LightArbitrator()
    if "controllers" not in store:
        store["controllers"] = {}
    if "hub" not in store:
        store["hub"] = None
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
        is_broadcast = not call.data.get(ATTR_ENTRY_ID) and not call.data.get(
            ATTR_DEVICE_ID
        )
        for controller in _resolve_target_controllers(hass, call):
            if is_broadcast and mood != MOOD_NIGHT and controller.is_night_locked:
                continue
            await controller.async_set_mood(mood)

    async def _handle_snooze(call: ServiceCall) -> None:
        minutes = call.data[ATTR_MINUTES]
        for controller in _resolve_target_controllers(hass, call):
            await controller.async_snooze(minutes=minutes)

    async def _handle_resume_auto(call: ServiceCall) -> None:
        targets = _resolve_target_controllers(hass, call)
        hub: HubController | None = _get_domain_store(hass).get("hub")
        if (
            hub is not None
            and not call.data.get(ATTR_ENTRY_ID)
            and not call.data.get(ATTR_DEVICE_ID)
        ):
            await hub.async_resume_all_auto()
            return
        for controller in targets:
            await controller.async_resume_auto()

    async def _handle_recalibrate(call: ServiceCall) -> None:
        for controller in _resolve_target_controllers(hass, call):
            await controller.async_recalibrate()

    async def _handle_set_night_mode(call: ServiceCall) -> None:
        enabled = bool(call.data[ATTR_ENABLED])
        store = _get_domain_store(hass)
        hub: HubController | None = store.get("hub")
        if hub is not None:
            await hub.async_set_night_mode(enabled)
            return
        target_mood = MOOD_NIGHT if enabled else MOOD_AUTO
        controllers = [
            c
            for c in store["controllers"].values()
            if enabled or not c.is_night_locked
        ]
        if controllers:
            await asyncio.gather(*(c.async_set_mood(target_mood) for c in controllers))

    async def _handle_set_emergency(call: ServiceCall) -> None:
        enabled = bool(call.data[ATTR_ENABLED])
        store = _get_domain_store(hass)
        hub: HubController | None = store.get("hub")
        if hub is not None:
            await hub.async_set_emergency_mode(enabled)
            return
        controllers = list(store["controllers"].values())
        if controllers:
            await asyncio.gather(*(c.async_set_emergency(enabled) for c in controllers))

    async def _handle_set_faker_mode(call: ServiceCall) -> None:
        enabled = bool(call.data[ATTR_ENABLED])
        hub: HubController | None = _get_domain_store(hass).get("hub")
        if hub is None:
            _LOGGER.warning(
                "Cannot toggle Faker Mode: Central Home Controller is not configured"
            )
            return
        await hub.async_set_faker_mode(enabled)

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
    hass.services.async_register(
        DOMAIN, SERVICE_SET_NIGHT_MODE, _handle_set_night_mode, schema=ENABLED_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EMERGENCY, _handle_set_emergency, schema=ENABLED_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_FAKER_MODE, _handle_set_faker_mode, schema=ENABLED_SCHEMA
    )


def _has_hub_entry(hass: HomeAssistant) -> bool:
    """Return True if a Central Home Controller config entry already exists."""
    return any(
        e.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_HUB or e.unique_id == HUB_UNIQUE_ID
        for e in hass.config_entries.async_entries(DOMAIN)
    )


async def async_setup_entry(hass: HomeAssistant, entry: LuminaConfigEntry) -> bool:
    """Set up Lumina Mood from a config entry (Room or Central Home Controller)."""
    store = _get_domain_store(hass)
    arbitrator: LightArbitrator = store["arbitrator"]

    if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_HUB:
        hub = HubController(hass, entry, arbitrator)
        await hub.async_start()
        entry.runtime_data = hub
        _async_register_services(hass)
        await async_register_frontend(hass)
        await hass.config_entries.async_forward_entry_setups(entry, HUB_PLATFORMS)
        store["hub"] = hub
        for room_ctrl in list(store["controllers"].values()):
            hub.attach_room(room_ctrl)
        entry.async_on_unload(entry.add_update_listener(async_reload_entry))
        return True

    controller = RoomController(hass, entry, arbitrator)
    await controller.async_start(attach_listeners=False)
    entry.runtime_data = controller

    _async_register_services(hass)
    await async_register_frontend(hass)

    await hass.config_entries.async_forward_entry_setups(entry, ROOM_PLATFORMS)
    controller.async_activate_listeners()

    store["controllers"][entry.entry_id] = controller
    hub: HubController | None = store.get("hub")
    if hub is not None:
        hub.attach_room(controller)
    elif not _has_hub_entry(hass) and not store.get("hub_discovery_triggered"):
        store["hub_discovery_triggered"] = True
        discovery_flow.async_create_flow(
            hass,
            DOMAIN,
            context={"source": SOURCE_INTEGRATION_DISCOVERY},
            data={},
        )

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LuminaConfigEntry) -> bool:
    """Unload a Lumina Mood config entry."""
    is_hub = entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_HUB
    platforms = HUB_PLATFORMS if is_hub else ROOM_PLATFORMS
    unload_ok = await hass.config_entries.async_unload_platforms(entry, platforms)
    if unload_ok:
        store = hass.data.get(DOMAIN, {})
        if is_hub:
            hub: HubController = entry.runtime_data  # type: ignore[assignment]
            await hub.async_stop()
            if store.get("hub") is hub:
                store["hub"] = None
        else:
            controller: RoomController = entry.runtime_data  # type: ignore[assignment]
            hub_ref: HubController | None = store.get("hub")
            if hub_ref is not None:
                hub_ref.detach_room(entry.entry_id)
            await controller.async_stop()
            store.get("controllers", {}).pop(entry.entry_id, None)

        if not store.get("controllers") and store.get("hub") is None:
            for service in ALL_SERVICES:
                if hass.services.has_service(DOMAIN, service):
                    hass.services.async_remove(DOMAIN, service)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: LuminaConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
