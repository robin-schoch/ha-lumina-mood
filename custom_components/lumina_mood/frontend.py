"""Frontend registration and WebSocket discovery API for the Lumina Mood card."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.const import EVENT_COMPONENT_LOADED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    DOMAIN,
    FRONTEND_SCRIPT_URL,
    FRONTEND_SCRIPT_VERSIONED_URL,
    MOODS_LIST,
    VERSION,
    WS_TYPE_GET_ROOMS,
)

if TYPE_CHECKING:
    from .controller import RoomController
    from .hub import HubController

_LOGGER = logging.getLogger(__name__)

_CARD_FILE = Path(__file__).parent / "frontend" / "lumina-mood-card.js"


def _entities_map_for_entry(
    ent_reg: er.EntityRegistry, entry_id: str
) -> dict[str, str]:
    """Map Lumina entity translation keys to entity_ids for a config entry."""
    prefix = f"{entry_id}_"
    result: dict[str, str] = {}
    for ent in er.async_entries_for_config_entry(ent_reg, entry_id):
        if ent.disabled_by is not None:
            continue
        unique_id = ent.unique_id or ""
        if unique_id.startswith(prefix):
            key = unique_id.removeprefix(prefix)
            result[key] = ent.entity_id
    return result


def _device_id_for_entry(dev_reg: dr.DeviceRegistry, entry_id: str) -> str | None:
    """Return the Home Assistant device ID for a Lumina config entry."""
    if hasattr(dev_reg, "async_get_device_by_identifier"):
        device = dev_reg.async_get_device_by_identifier((DOMAIN, entry_id), entry_id)
    else:
        device = dev_reg.async_get_device(identifiers={(DOMAIN, entry_id)})
    return device.id if device is not None else None


def build_rooms_payload(hass: HomeAssistant) -> dict[str, Any]:
    """Build the auto-discovery payload consumed by the Lumina Mood card & editor."""
    store = hass.data.get(DOMAIN, {})
    controllers: dict[str, RoomController] = store.get("controllers", {})
    hub: HubController | None = store.get("hub")

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)

    hub_payload: dict[str, Any] | None = None
    if hub is not None:
        hub_payload = {
            "entry_id": hub.entry_id,
            "device_id": _device_id_for_entry(dev_reg, hub.entry_id),
            "name": hub.hub_name,
            "entities": _entities_map_for_entry(ent_reg, hub.entry_id),
        }

    rooms_payload: list[dict[str, Any]] = []
    for controller in sorted(controllers.values(), key=lambda c: c.room_name.lower()):
        area_icon: str | None = None
        for aid in controller.area_ids:
            area = area_reg.async_get_area(aid)
            if area is not None and getattr(area, "icon", None):
                area_icon = area.icon
                break

        rooms_payload.append(
            {
                "entry_id": controller.entry_id,
                "device_id": _device_id_for_entry(dev_reg, controller.entry_id),
                "name": controller.room_name,
                "area_ids": list(controller.area_ids),
                "icon": area_icon,
                "entities": _entities_map_for_entry(ent_reg, controller.entry_id),
            }
        )

    return {
        "version": VERSION,
        "moods": list(MOODS_LIST),
        "hub": hub_payload,
        "rooms": rooms_payload,
    }


def _make_ws_handler(websocket_api: Any) -> Any:
    """Create the `lumina_mood/get_rooms` WebSocket command handler."""

    @websocket_api.websocket_command({vol.Required("type"): WS_TYPE_GET_ROOMS})
    @callback
    def websocket_get_rooms(
        hass: HomeAssistant,
        connection: Any,
        msg: dict[str, Any],
    ) -> None:
        """Return all configured Lumina Mood rooms and the optional Central Hub."""
        connection.send_result(msg["id"], build_rooms_payload(hass))

    return websocket_get_rooms


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Idempotently register the Lumina Mood WS API, static card JS, and extra module."""
    store = hass.data.setdefault(DOMAIN, {})
    lock: asyncio.Lock = store.setdefault("frontend_lock", asyncio.Lock())

    async with lock:
        # 1. WebSocket discovery command
        if not store.get("ws_registered"):
            try:
                from homeassistant.components import websocket_api

                handler = _make_ws_handler(websocket_api)
                websocket_api.async_register_command(hass, handler)
                store["ws_registered"] = True
            except ImportError:
                _LOGGER.debug(
                    "websocket_api unavailable; skipping WS command registration"
                )

        # 2. Static path serving the zero-dependency Lovelace card module
        if not store.get("static_registered") and getattr(hass, "http", None) is not None:
            try:
                from homeassistant.components.http import StaticPathConfig

                await hass.http.async_register_static_paths(
                    [
                        StaticPathConfig(
                            FRONTEND_SCRIPT_URL,
                            str(_CARD_FILE),
                            cache_headers=True,
                        )
                    ]
                )
                store["static_registered"] = True
            except ImportError:
                _LOGGER.debug(
                    "http component unavailable; skipping static path registration"
                )

        # 3. Auto-load the card JS into Home Assistant's frontend (zero manual resource setup)
        try:
            from homeassistant.components.frontend import (
                DATA_EXTRA_MODULE_URL,
                add_extra_js_url,
            )
        except ImportError:
            _LOGGER.debug(
                "frontend component unavailable; skipping extra JS registration"
            )
            return

        @callback
        def _register_extra_js() -> bool:
            if store.get("extra_js_registered"):
                return True
            if DATA_EXTRA_MODULE_URL not in hass.data:
                return False
            add_extra_js_url(hass, FRONTEND_SCRIPT_VERSIONED_URL)
            store["extra_js_registered"] = True
            return True

        if not _register_extra_js() and not store.get("frontend_listener_registered"):
            store["frontend_listener_registered"] = True
            unsub_holder: list[Any] = []

            @callback
            def _on_component_loaded(event: Event) -> None:
                if (
                    event.data.get("component") == "frontend"
                    and _register_extra_js()
                    and unsub_holder
                ):
                    unsub = unsub_holder.pop()
                    unsub()

            unsub_holder.append(
                hass.bus.async_listen(EVENT_COMPONENT_LOADED, _on_component_loaded)
            )
