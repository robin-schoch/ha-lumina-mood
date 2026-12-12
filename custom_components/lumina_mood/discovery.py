"""Zero-click Area discovery and automatic light role classification."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
)
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    entity_registry as er,
)

from .const import CONF_AREA_ID, CONF_AREA_IDS, DOMAIN

OCCUPANCY_DEVICE_CLASSES: frozenset[str] = frozenset(
    {
        BinarySensorDeviceClass.OCCUPANCY,
        BinarySensorDeviceClass.MOTION,
        BinarySensorDeviceClass.PRESENCE,
    }
)

ACCENT_KEYWORDS: tuple[str, ...] = (
    "gradient",
    "strip",
    "lightstrip",
    "accent",
    "backlight",
    "ambient",
    "play",
    "signe",
    "tube",
    "neon",
    "led",
    "tv_light",
    "cabinet",
    "under_cabinet",
)

SECONDARY_KEYWORDS: tuple[str, ...] = (
    "lamp",
    "table",
    "floor",
    "desk",
    "bedside",
    "nightstand",
    "sconce",
    "wall",
    "shelf",
    "mood",
    "corner",
    "reading",
    "iris",
    "bloom",
    "go",
)

VIDEO_MEDIA_DEVICE_CLASSES: frozenset[str] = frozenset({"tv", "receiver"})
VIDEO_MEDIA_KEYWORDS: tuple[str, ...] = (
    "tv",
    "television",
    "apple_tv",
    "appletv",
    "shield",
    "chromecast",
    "roku",
    "fire_tv",
    "projector",
    "plex",
    "kodi",
    "lg_webos",
    "samsung",
    "bravia",
)


@dataclass(frozen=True)
class AreaDevices:
    """Resolved devices and sensors for a room."""

    occupancy_sensors: tuple[str, ...]
    illuminance_sensors: tuple[str, ...]
    primary_lights: tuple[str, ...]
    secondary_lights: tuple[str, ...]
    accent_lights: tuple[str, ...]
    media_players: tuple[str, ...]
    weather_entity: str | None

    @property
    def all_lights(self) -> tuple[str, ...]:
        """Return deduplicated tuple of all managed lights."""
        seen: set[str] = set()
        result: list[str] = []
        for entity_id in (
            *self.primary_lights,
            *self.secondary_lights,
            *self.accent_lights,
        ):
            if entity_id not in seen:
                seen.add(entity_id)
                result.append(entity_id)
        return tuple(result)


def classify_light_role(
    entity_id: str,
    friendly_name: str = "",
    *,
    has_gradient_select: bool = False,
) -> str:
    """Classify a light entity into 'primary', 'secondary', or 'accent'."""
    if has_gradient_select:
        return "accent"

    haystack = f"{entity_id} {friendly_name}".lower().replace("-", "_").replace(" ", "_")
    if any(kw in haystack for kw in ACCENT_KEYWORDS):
        return "accent"
    if any(kw in haystack for kw in SECONDARY_KEYWORDS):
        return "secondary"
    return "primary"


def gradient_select_entity_id(light_entity_id: str) -> str:
    """Return the companion Hue/Zigbee gradient select entity_id for a light."""
    object_id = light_entity_id.split(".", 1)[-1]
    return f"select.{object_id}_gradient_scene"


def discover_best_weather_entity(hass: HomeAssistant) -> str | None:
    """Deterministically select the single best weather.* entity in HA.

    Prefers an entity that reports numeric `cloud_coverage`, then
    `weather.forecast_home`, then the alphabetically first valid weather entity.
    """
    weather_ids = sorted(hass.states.async_entity_ids("weather"))
    if not weather_ids:
        return None

    with_clouds: list[str] = []
    valid: list[str] = []
    for entity_id in weather_ids:
        state = hass.states.get(entity_id)
        if state is None or state.state in ("unavailable", "unknown"):
            continue
        valid.append(entity_id)
        if state.attributes.get("cloud_coverage") is not None:
            with_clouds.append(entity_id)

    for preferred in ("weather.forecast_home", "weather.home"):
        if preferred in with_clouds:
            return preferred
    if with_clouds:
        return with_clouds[0]
    for preferred in ("weather.forecast_home", "weather.home"):
        if preferred in valid:
            return preferred
    return valid[0] if valid else weather_ids[0]


def normalize_area_ids(config: Mapping[str, Any]) -> tuple[str, ...]:
    """Extract deduplicated area IDs from config/options (supports single or multi-area)."""
    raw_multi = config.get(CONF_AREA_IDS)
    if isinstance(raw_multi, (list, tuple, set)):
        cleaned = [str(aid) for aid in raw_multi if aid]
        if cleaned:
            return tuple(dict.fromkeys(cleaned))

    raw_single = config.get(CONF_AREA_ID)
    if isinstance(raw_single, str) and raw_single:
        return (raw_single,)
    return ()


def discover_areas_devices(
    hass: HomeAssistant,
    area_ids: Iterable[str],
    *,
    excluded_lights: set[str] | None = None,
) -> AreaDevices:
    """Auto-discover and merge all sensors, lights, and TVs across one or more HA Areas."""
    excluded = excluded_lights or set()
    weather_entity = discover_best_weather_entity(hass)
    target_areas = {aid for aid in area_ids if aid}

    if not target_areas:
        return AreaDevices(
            occupancy_sensors=(),
            illuminance_sensors=(),
            primary_lights=(),
            secondary_lights=(),
            accent_lights=(),
            media_players=(),
            weather_entity=weather_entity,
        )

    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    device_ids_in_areas = {
        device.id
        for device in device_reg.devices.values()
        if device.area_id in target_areas
    }

    occupancy: list[str] = []
    illuminance: list[str] = []
    raw_lights: list[tuple[str, str]] = []
    media_players: list[str] = []
    all_select_ids: set[str] = set()

    # First collect select entities so we know which lights have gradient selects
    for entry in entity_reg.entities.values():
        if entry.disabled_by is not None:
            continue
        if entry.domain == "select":
            all_select_ids.add(entry.entity_id)

    for entry in entity_reg.entities.values():
        if entry.disabled_by is not None or entry.hidden_by is not None:
            continue
        if entry.platform == DOMAIN:
            # Never auto-discover our own diagnostic/control entities!
            continue

        in_area = entry.area_id in target_areas or (
            entry.area_id is None and entry.device_id in device_ids_in_areas
        )
        if not in_area:
            continue

        state = hass.states.get(entry.entity_id)
        dev_class = (
            entry.device_class
            or entry.original_device_class
            or (state.attributes.get("device_class") if state else None)
        )
        friendly_name = (
            entry.name
            or entry.original_name
            or (state.attributes.get("friendly_name", "") if state else "")
            or ""
        )

        if entry.domain == "binary_sensor" and dev_class in OCCUPANCY_DEVICE_CLASSES:
            occupancy.append(entry.entity_id)
        elif entry.domain == "sensor" and dev_class == SensorDeviceClass.ILLUMINANCE:
            illuminance.append(entry.entity_id)
        elif entry.domain == "light":
            if entry.entity_id not in excluded:
                raw_lights.append((entry.entity_id, friendly_name))
        elif entry.domain == "media_player":
            haystack = f"{entry.entity_id} {friendly_name}".lower()
            if dev_class in VIDEO_MEDIA_DEVICE_CLASSES or any(
                kw in haystack for kw in VIDEO_MEDIA_KEYWORDS
            ):
                media_players.append(entry.entity_id)

    # Filter out HA light groups whose child entities are already in raw_lights
    # so we control individual bulbs with proper roles rather than double-calling.
    raw_light_ids = {eid for eid, _ in raw_lights}
    filtered_lights: list[tuple[str, str]] = []
    for eid, name in sorted(raw_lights, key=lambda item: item[0]):
        state = hass.states.get(eid)
        child_ids = (
            set(state.attributes.get("entity_id", ()))
            if state and isinstance(state.attributes.get("entity_id"), (list, tuple))
            else set()
        )
        if child_ids and child_ids.issubset(raw_light_ids):
            continue
        filtered_lights.append((eid, name))

    primary: list[str] = []
    secondary: list[str] = []
    accent: list[str] = []

    for eid, name in filtered_lights:
        grad_select = gradient_select_entity_id(eid)
        has_grad = grad_select in all_select_ids or hass.states.get(grad_select) is not None
        role = classify_light_role(eid, name, has_gradient_select=has_grad)
        if role == "accent":
            accent.append(eid)
        elif role == "secondary":
            secondary.append(eid)
        else:
            primary.append(eid)

    # If a space has ONLY 1 light total — ensure it's always active as primary.
    if len(filtered_lights) == 1 and not primary:
        primary = [filtered_lights[0][0]]
        secondary = []
        accent = []

    return AreaDevices(
        occupancy_sensors=tuple(sorted(set(occupancy))),
        illuminance_sensors=tuple(sorted(set(illuminance))),
        primary_lights=tuple(primary),
        secondary_lights=tuple(secondary),
        accent_lights=tuple(accent),
        media_players=tuple(sorted(set(media_players))),
        weather_entity=weather_entity,
    )


def discover_area_devices(
    hass: HomeAssistant,
    area_id: str | None,
    *,
    excluded_lights: set[str] | None = None,
) -> AreaDevices:
    """Auto-discover all relevant devices in a single Home Assistant Area."""
    return discover_areas_devices(
        hass,
        (area_id,) if area_id else (),
        excluded_lights=excluded_lights,
    )


def get_area_name(hass: HomeAssistant, area_id: str) -> str:
    """Return human-readable area name for an area_id."""
    area_reg = ar.async_get(hass)
    area = area_reg.async_get_area(area_id)
    return area.name if area else area_id


def get_areas_title(hass: HomeAssistant, area_ids: Iterable[str]) -> str:
    """Return a clean human-readable title for one or more HA Areas."""
    names = [get_area_name(hass, aid) for aid in area_ids if aid]
    if not names:
        return "Room"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} & {names[1]}"
    return f"{', '.join(names[:-1])} & {names[-1]}"
