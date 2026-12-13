"""Zero-click Area discovery, HA Label tagging, and automatic light classification."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr

from .const import (
    CONF_AREA_ID,
    CONF_AREA_IDS,
    DOMAIN,
    LABEL_ACCENT_ALIASES,
    LABEL_ALLOW_NIGHT_ALIASES,
    LABEL_EXCLUDE_ALIASES,
    LABEL_NO_MOOD_PREFIXES,
    LABEL_NO_NIGHT_ALIASES,
    LABEL_ONLY_MOOD_PREFIXES,
    LABEL_PRIMARY_ALIASES,
    LABEL_SECONDARY_ALIASES,
    MOOD_NIGHT,
    MOODS_LIST,
)

_LOGGER = logging.getLogger(__name__)

OCCUPANCY_DEVICE_CLASSES: frozenset[str] = frozenset(
    {
        BinarySensorDeviceClass.OCCUPANCY,
        BinarySensorDeviceClass.MOTION,
        BinarySensorDeviceClass.PRESENCE,
    }
)

DOOR_DEVICE_CLASSES: frozenset[str] = frozenset(
    {
        BinarySensorDeviceClass.DOOR,
        "door",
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
    """Resolved devices, sensors, and light classification metadata for a room/zone."""

    occupancy_sensors: tuple[str, ...]
    illuminance_sensors: tuple[str, ...]
    primary_lights: tuple[str, ...]
    secondary_lights: tuple[str, ...]
    accent_lights: tuple[str, ...]
    media_players: tuple[str, ...]
    weather_entity: str | None
    door_sensors: tuple[str, ...] = ()
    excluded_lights: tuple[str, ...] = ()
    no_night_lights: tuple[str, ...] = ()
    only_moods_by_light: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    blocked_moods_by_light: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    light_reasons: Mapping[str, str] = field(default_factory=dict)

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


def _normalize_tag(tag: str) -> str:
    return tag.strip().lower().replace("-", "_").replace(" ", "_")


def _resolve_label_ids_to_tags(hass: HomeAssistant, raw_ids: set[str]) -> set[str]:
    """Normalize raw label IDs and look up their human-readable names in label_registry."""
    tags: set[str] = {_normalize_tag(lid) for lid in raw_ids if lid}
    if raw_ids:
        try:
            label_reg = lr.async_get(hass)
            for lid in raw_ids:
                label_obj = label_reg.async_get_label(lid)
                if label_obj is not None and getattr(label_obj, "name", None):
                    tags.add(_normalize_tag(label_obj.name))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not resolve HA label registry names: %s", err)
    return tags


def resolve_entity_tags(
    hass: HomeAssistant,
    entity_entry: Any,
    device_entry: Any | None = None,
) -> set[str]:
    """Collect normalized HA Label IDs and names from an entity and its parent device."""
    raw_ids: set[str] = set()
    ent_labels = getattr(entity_entry, "labels", None)
    if ent_labels:
        raw_ids.update(str(lbl) for lbl in ent_labels)
    if device_entry is not None:
        dev_labels = getattr(device_entry, "labels", None)
        if dev_labels:
            raw_ids.update(str(lbl) for lbl in dev_labels)
    return _resolve_label_ids_to_tags(hass, raw_ids)


def resolve_area_tags(hass: HomeAssistant, area_id: str | None) -> set[str]:
    """Collect normalized HA Label IDs and names assigned directly to an Area."""
    if not area_id:
        return set()
    area_reg = ar.async_get(hass)
    area = area_reg.async_get_area(area_id)
    if area is None:
        return set()
    raw_ids = {str(lbl) for lbl in (getattr(area, "labels", None) or ()) if lbl}
    return _resolve_label_ids_to_tags(hass, raw_ids)


def parse_mood_tag_rules(tags: set[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Extract (only_moods, blocked_moods) from normalized HA Label tags.

    Supports:
    - `lumina_only_<mood>` / `only_<mood>` (e.g. `lumina_only_cook`, `lumina_only_clean`)
    - `lumina_no_<mood>` / `no_<mood>` (e.g. `lumina_no_night`, `lumina_no_movie`)
    - `lumina_day_only` / `day_only` (alias for blocking `night`)
    """
    valid_moods = set(MOODS_LIST)
    only_moods: set[str] = set()
    blocked_moods: set[str] = set()

    for raw in tags:
        tag = _normalize_tag(raw)
        if tag in LABEL_NO_NIGHT_ALIASES:
            blocked_moods.add(MOOD_NIGHT)
            continue
        for prefix in LABEL_ONLY_MOOD_PREFIXES:
            if tag.startswith(prefix):
                mood = tag[len(prefix) :]
                if mood in valid_moods:
                    only_moods.add(mood)
        for prefix in LABEL_NO_MOOD_PREFIXES:
            if tag.startswith(prefix):
                mood = tag[len(prefix) :]
                if mood in valid_moods:
                    blocked_moods.add(mood)

    return tuple(sorted(only_moods)), tuple(sorted(blocked_moods))


def classify_light_with_reason(
    entity_id: str,
    friendly_name: str = "",
    *,
    has_gradient_select: bool = False,
    labels: set[str] | None = None,
) -> tuple[str, str]:
    """Classify a light into ('primary'|'secondary'|'accent', reason)."""
    norm_labels = {_normalize_tag(lbl) for lbl in (labels or ())}

    # 1. Explicit Home Assistant Labels (highest priority!)
    if norm_labels & LABEL_ACCENT_ALIASES:
        matched = min(norm_labels & LABEL_ACCENT_ALIASES)
        return "accent", f"label:{matched}"
    if norm_labels & LABEL_SECONDARY_ALIASES:
        matched = min(norm_labels & LABEL_SECONDARY_ALIASES)
        return "secondary", f"label:{matched}"
    if norm_labels & LABEL_PRIMARY_ALIASES:
        matched = min(norm_labels & LABEL_PRIMARY_ALIASES)
        return "primary", f"label:{matched}"

    # 2. Companion Hue/Zigbee gradient select entity
    if has_gradient_select:
        return "accent", "gradient_select"

    # 3. Name / entity_id keyword heuristics
    haystack = f"{entity_id} {friendly_name}".lower().replace("-", "_").replace(" ", "_")
    for kw in ACCENT_KEYWORDS:
        if kw in haystack:
            return "accent", f"keyword:{kw}"
    for kw in SECONDARY_KEYWORDS:
        if kw in haystack:
            return "secondary", f"keyword:{kw}"

    return "primary", "default"


def classify_light_role(
    entity_id: str,
    friendly_name: str = "",
    *,
    has_gradient_select: bool = False,
    labels: set[str] | None = None,
) -> str:
    """Classify a light entity into 'primary', 'secondary', or 'accent'."""
    role, _ = classify_light_with_reason(
        entity_id,
        friendly_name,
        has_gradient_select=has_gradient_select,
        labels=labels,
    )
    return role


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
    """Auto-discover and merge sensors, door triggers, lights, and TVs across HA Areas."""
    excluded = set(excluded_lights or ())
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
            door_sensors=(),
            excluded_lights=tuple(sorted(excluded)),
            light_reasons={},
        )

    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    # Use official HA 2026+ helpers (avoid deprecated mapping access on device_reg.devices)
    device_ids_in_areas: set[str] = set()
    if hasattr(dr, "async_entries_for_area"):
        for aid in target_areas:
            for dev in dr.async_entries_for_area(device_reg, aid):
                device_ids_in_areas.add(dev.id)
    else:
        for dev in device_reg.devices.values():
            if dev.area_id in target_areas:
                device_ids_in_areas.add(dev.id)

    def _get_device(device_id: str | None) -> Any | None:
        if not device_id:
            return None
        if hasattr(device_reg, "async_get"):
            return device_reg.async_get(device_id)
        return device_reg.devices.get(device_id)

    area_tags_by_id: dict[str, set[str]] = {
        aid: resolve_area_tags(hass, aid) for aid in target_areas
    }

    occupancy: list[str] = []
    doors: list[str] = []
    illuminance: list[str] = []
    raw_lights: list[tuple[str, str, set[str], str | None]] = []
    media_players: list[str] = []
    all_select_ids: set[str] = set()
    labeled_excluded_lights: set[str] = set()

    # Collect select entities so we know which lights have companion gradient selects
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

        dev_entry = _get_device(entry.device_id)
        effective_area_id = entry.area_id or (
            getattr(dev_entry, "area_id", None) if dev_entry is not None else None
        )
        tags = resolve_entity_tags(hass, entry, dev_entry)

        # Any light or sensor tagged lumina_ignore / lumina_exclude is skipped!
        if tags & LABEL_EXCLUDE_ALIASES:
            if entry.domain == "light":
                labeled_excluded_lights.add(entry.entity_id)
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

        if entry.domain == "binary_sensor":
            if dev_class in OCCUPANCY_DEVICE_CLASSES:
                occupancy.append(entry.entity_id)
            elif dev_class in DOOR_DEVICE_CLASSES:
                doors.append(entry.entity_id)
        elif entry.domain == "sensor" and dev_class == SensorDeviceClass.ILLUMINANCE:
            illuminance.append(entry.entity_id)
        elif entry.domain == "light":
            if entry.entity_id not in excluded:
                raw_lights.append((entry.entity_id, friendly_name, tags, effective_area_id))
        elif entry.domain == "media_player":
            haystack = f"{entry.entity_id} {friendly_name}".lower()
            if dev_class in VIDEO_MEDIA_DEVICE_CLASSES or any(
                kw in haystack for kw in VIDEO_MEDIA_KEYWORDS
            ):
                media_players.append(entry.entity_id)

    # Filter out HA light groups whose child entities are already in raw_lights
    raw_light_ids = {eid for eid, _, _, _ in raw_lights}
    filtered_lights: list[tuple[str, str, set[str], str | None]] = []
    for eid, name, tags, light_area_id in sorted(raw_lights, key=lambda item: item[0]):
        state = hass.states.get(eid)
        child_ids = (
            set(state.attributes.get("entity_id", ()))
            if state and isinstance(state.attributes.get("entity_id"), (list, tuple))
            else set()
        )
        if child_ids and child_ids.issubset(raw_light_ids):
            continue
        filtered_lights.append((eid, name, tags, light_area_id))

    primary: list[str] = []
    secondary: list[str] = []
    accent: list[str] = []
    no_night: list[str] = []
    only_moods_map: dict[str, tuple[str, ...]] = {}
    blocked_moods_map: dict[str, tuple[str, ...]] = {}
    reasons: dict[str, str] = {}

    for eid, name, tags, light_area_id in filtered_lights:
        grad_select = gradient_select_entity_id(eid)
        has_grad = grad_select in all_select_ids or hass.states.get(grad_select) is not None
        role, reason = classify_light_with_reason(
            eid, name, has_gradient_select=has_grad, labels=tags
        )
        only_moods, blocked_moods = parse_mood_tag_rules(tags)
        blocked_set = set(blocked_moods)

        area_tags = area_tags_by_id.get(light_area_id or "", set())
        area_blocks_night = bool(area_tags & LABEL_NO_NIGHT_ALIASES) and not bool(
            tags & LABEL_ALLOW_NIGHT_ALIASES
        )
        if area_blocks_night:
            blocked_set.add(MOOD_NIGHT)

        reason_notes = [reason]
        if only_moods:
            only_moods_map[eid] = only_moods
            reason_notes.append(f"only:{','.join(only_moods)}")
        if blocked_set:
            sorted_blocked = tuple(sorted(blocked_set))
            blocked_moods_map[eid] = sorted_blocked
            if MOOD_NIGHT in blocked_set:
                no_night.append(eid)
            reason_notes.append(f"no:{','.join(sorted_blocked)}")

        reasons[eid] = f"{role} ({', '.join(reason_notes)})"
        if role == "accent":
            accent.append(eid)
        elif role == "secondary":
            secondary.append(eid)
        else:
            primary.append(eid)

    # If a space has ONLY 1 light total and it wasn't explicitly labeled — promote to primary
    if len(filtered_lights) == 1 and not primary:
        only_eid, _, only_tags, _ = filtered_lights[0]
        if not (only_tags & (LABEL_SECONDARY_ALIASES | LABEL_ACCENT_ALIASES)):
            primary = [only_eid]
            secondary = []
            accent = []
            extra: list[str] = ["single_light_room"]
            if only_eid in only_moods_map:
                extra.append(f"only:{','.join(only_moods_map[only_eid])}")
            if only_eid in blocked_moods_map:
                extra.append(f"no:{','.join(blocked_moods_map[only_eid])}")
            reasons[only_eid] = f"primary ({', '.join(extra)})"

    all_excluded = sorted(excluded | labeled_excluded_lights)
    return AreaDevices(
        occupancy_sensors=tuple(sorted(set(occupancy))),
        illuminance_sensors=tuple(sorted(set(illuminance))),
        primary_lights=tuple(primary),
        secondary_lights=tuple(secondary),
        accent_lights=tuple(accent),
        media_players=tuple(sorted(set(media_players))),
        weather_entity=weather_entity,
        door_sensors=tuple(sorted(set(doors))),
        excluded_lights=tuple(all_excluded),
        no_night_lights=tuple(sorted(set(no_night))),
        only_moods_by_light=only_moods_map,
        blocked_moods_by_light=blocked_moods_map,
        light_reasons=reasons,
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
