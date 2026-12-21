"""Zero-click Area discovery, HA Label tagging, and automatic light classification."""

from __future__ import annotations

import logging
import re
import unicodedata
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
    LABEL_ALLOW_TV_ALIASES,
    LABEL_EXCLUDE_ALIASES,
    LABEL_INCLUDE_ALIASES,
    LABEL_NIGHT_LOCK_ALIASES,
    LABEL_NO_FAKER_ALIASES,
    LABEL_NO_MOOD_PREFIXES,
    LABEL_NO_NIGHT_ALIASES,
    LABEL_NO_TV_ALIASES,
    LABEL_ONLY_MOOD_PREFIXES,
    LABEL_PRIMARY_ALIASES,
    LABEL_ROOM_PREFIXES,
    LABEL_SECONDARY_ALIASES,
    LABEL_TV_ALIASES,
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
    "sony",
    "philips",
    "hisense",
    "tcl",
    "panasonic",
    "vizio",
    "beamer",
    "fernseher",
    "android_tv",
    "google_tv",
)

_RAW_TARGET_KEYWORDS: tuple[str, ...] = (
    "moving_target",
    "still_target",
    "static_target",
    "radar_moving",
    "radar_still",
)

_GLOBAL_MMWAVE_KEYWORDS: tuple[str, ...] = (
    *_RAW_TARGET_KEYWORDS,
    "all_zones",
    "any_zone",
    "global_presence",
    "global_occupancy",
    "overall_presence",
    "overall_occupancy",
    "total_presence",
    "total_occupancy",
)

_GLOBAL_MMWAVE_EXACT_NAMES: frozenset[str] = frozenset(
    {
        "complete",
        "gesamt",
        "alle",
        "all",
        "whole",
        "entire",
        "total",
        "global",
        "overall",
        "everything",
    }
)

_ZONE_ENTITY_RE = re.compile(
    r"(?:^|_)(?:zone|bereich|region|sector|area|z)_?\d+(?:$|_)"
)
_FP2_GLOBAL_RE = re.compile(r"(?:^|_)presence_sensor_1(?:$|_)")
_FP2_ZONE_RE = re.compile(r"(?:^|_)presence_sensor_[2-9]\d*(?:$|_)")
_GENERIC_GLOBAL_SUFFIX_RE = re.compile(
    r"(?:^|_)(?:presence|occupancy|motion|mmwave|radar|target|radar_target|human_presence|complete|gesamt)$"
)
_ZONE_TRAILING_SUFFIX_RE = re.compile(
    r"(?:_(?:occupancy|presence|motion|zone|sensor|radar))+$"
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
    tv_off_lights: tuple[str, ...] = ()
    only_moods_by_light: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    blocked_moods_by_light: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    suppressed_occupancy_sensors: tuple[str, ...] = ()
    light_reasons: Mapping[str, str] = field(default_factory=dict)
    area_night_lock: bool = False
    area_no_faker: bool = False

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


def _tag_variants(text: str) -> set[str]:
    """Return normalized tag + ASCII/German-umlaut folded variants for area matching."""
    norm = _normalize_tag(text)
    if not norm:
        return set()
    variants = {norm}
    umlaut = (
        norm.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )
    variants.add(umlaut)
    nfkd = unicodedata.normalize("NFKD", norm)
    ascii_folded = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    if ascii_folded:
        variants.add(ascii_folded)
    return variants


def _build_area_token_map(
    hass: HomeAssistant,
    extra_area_ids: Iterable[str] = (),
) -> dict[str, set[str]]:
    """Map normalized area IDs/names (with umlaut/ASCII folding) to HA area_ids."""
    token_map: dict[str, set[str]] = {}
    area_reg = ar.async_get(hass)

    def _register(aid: str, name: str | None = None) -> None:
        for token in _tag_variants(aid):
            token_map.setdefault(token, set()).add(aid)
        if name:
            for token in _tag_variants(name):
                token_map.setdefault(token, set()).add(aid)

    areas: Iterable[Any] = ()
    if hasattr(area_reg, "async_list_areas"):
        areas = area_reg.async_list_areas()
    elif hasattr(area_reg, "areas") and isinstance(area_reg.areas, Mapping):
        areas = area_reg.areas.values()

    for area in areas:
        aid = getattr(area, "id", None)
        if aid:
            _register(str(aid), getattr(area, "name", None))

    for aid in extra_area_ids:
        if aid:
            area = area_reg.async_get_area(aid) if hasattr(area_reg, "async_get_area") else None
            _register(aid, getattr(area, "name", None) if area is not None else None)

    return token_map


def parse_room_tag_targets(
    tags: set[str],
    area_token_map: Mapping[str, set[str]],
) -> tuple[set[str], set[str]]:
    """Extract (matched_area_ids, raw_room_tokens) from `lumina_room_<area>` labels."""
    matched_areas: set[str] = set()
    raw_tokens: set[str] = set()
    for raw in tags:
        tag = _normalize_tag(raw)
        for prefix in LABEL_ROOM_PREFIXES:
            if tag.startswith(prefix):
                suffix = tag[len(prefix) :].strip("_")
                if not suffix:
                    continue
                raw_tokens.add(suffix)
                for variant in _tag_variants(suffix):
                    if variant in area_token_map:
                        matched_areas.update(area_token_map[variant])
    return matched_areas, raw_tokens


def _entity_text(entry: Any, state: Any | None = None) -> tuple[str, str]:
    """Return normalized (object_id, friendly_name) for heuristic inspection."""
    object_id = _normalize_tag(str(getattr(entry, "entity_id", "")).split(".", 1)[-1])
    raw_name = (
        getattr(entry, "name", None)
        or getattr(entry, "original_name", None)
        or (state.attributes.get("friendly_name", "") if state else "")
        or ""
    )
    return object_id, _normalize_tag(str(raw_name))


def _is_raw_radar_target(entry: Any, state: Any | None = None) -> bool:
    """Return True for raw LD2410/LD2450 moving_target / still_target sub-entities."""
    object_id, name = _entity_text(entry, state)
    haystack = f"{object_id} {name}"
    return any(kw in haystack for kw in _RAW_TARGET_KEYWORDS)


def _looks_like_zone_entity(entry: Any, state: Any | None = None) -> bool:
    """Return True if an occupancy entity represents a specific radar zone."""
    object_id, name = _entity_text(entry, state)
    return bool(
        _ZONE_ENTITY_RE.search(object_id)
        or _ZONE_ENTITY_RE.search(name)
        or _FP2_ZONE_RE.search(object_id)
        or _FP2_ZONE_RE.search(name)
    )


def _match_zone_name_to_areas(
    entry: Any,
    dev_entry: Any | None,
    state: Any | None,
    area_token_map: Mapping[str, set[str]],
) -> set[str]:
    """Match a multi-zone mmWave entity's name to exact HA Area names (zero-click!).

    For example, an Aqara FP2 mounted in Küche exposing zones named `Küche`,
    `Esszimmer`, `Wohnzimmer`, and `complete` automatically maps each named zone
    to its matching Home Assistant Area without touching a single setting.
    """
    dev_prefixes: list[str] = []
    if dev_entry is not None:
        for attr in ("name_by_user", "name"):
            raw_dev = getattr(dev_entry, attr, None)
            if raw_dev:
                norm_dev = _normalize_tag(str(raw_dev))
                if norm_dev:
                    dev_prefixes.append(norm_dev)

    def _lookup(raw_text: str | None) -> set[str]:
        if not raw_text:
            return set()
        norm = _normalize_tag(str(raw_text))
        if not norm:
            return set()
        candidates = [norm]
        for prefix in dev_prefixes:
            if norm.startswith(f"{prefix}_"):
                candidates.append(norm[len(prefix) + 1 :])
        for cand in list(candidates):
            stripped = _ZONE_TRAILING_SUFFIX_RE.sub("", cand).strip("_")
            if stripped and stripped != cand:
                candidates.append(stripped)
        for cand in candidates:
            for variant in _tag_variants(cand):
                if variant in area_token_map:
                    return set(area_token_map[variant])
        return set()

    # Strict priority: user-assigned entity name -> state friendly_name -> original_name -> object_id
    for raw_source in (
        getattr(entry, "name", None),
        state.attributes.get("friendly_name") if state else None,
        getattr(entry, "original_name", None),
        str(getattr(entry, "entity_id", "")).split(".", 1)[-1],
    ):
        matched = _lookup(raw_source)
        if matched:
            return matched
    return set()


def _is_global_mmwave_entity(
    entry: Any,
    siblings: Iterable[tuple[Any, Any | None]],
    state: Any | None = None,
) -> bool:
    """Return True if an inherited occupancy entity is a whole-radar aggregate sensor."""
    object_id, name = _entity_text(entry, state)
    haystack = f"{object_id} {name}"

    if any(kw in haystack for kw in _GLOBAL_MMWAVE_KEYWORDS):
        return True

    if name in _GLOBAL_MMWAVE_EXACT_NAMES or object_id in _GLOBAL_MMWAVE_EXACT_NAMES:
        return True

    sibling_list = list(siblings)
    sibling_has_fp2_zone = any(
        _FP2_ZONE_RE.search(_entity_text(s_entry, s_state)[0])
        or _FP2_ZONE_RE.search(_entity_text(s_entry, s_state)[1])
        for s_entry, s_state in sibling_list
    )
    if sibling_has_fp2_zone and (
        _FP2_GLOBAL_RE.search(object_id) or _FP2_GLOBAL_RE.search(name)
    ):
        return True

    if _looks_like_zone_entity(entry, state):
        return False

    sibling_has_zone = any(
        _looks_like_zone_entity(s_entry, s_state) for s_entry, s_state in sibling_list
    )
    if sibling_has_zone:
        return True

    return bool(
        sibling_list
        and (
            _GENERIC_GLOBAL_SUFFIX_RE.search(object_id)
            or _GENERIC_GLOBAL_SUFFIX_RE.search(name)
        )
    )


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
    area_token_map = _build_area_token_map(hass, target_areas)

    def _resolve_entity_only_tags(entry: Any) -> set[str]:
        ent_labels = getattr(entry, "labels", None)
        if not ent_labels:
            return set()
        return _resolve_label_ids_to_tags(hass, {str(lbl) for lbl in ent_labels if lbl})

    def _get_dev_class(entry: Any, state: Any | None) -> str | None:
        return (
            entry.device_class
            or entry.original_device_class
            or (state.attributes.get("device_class") if state else None)
        )

    occupancy_candidates: list[tuple[Any, Any | None, bool]] = []
    suppressed_occupancy: list[str] = []
    doors: list[str] = []
    illuminance: list[str] = []
    raw_lights: list[tuple[str, str, set[str], str | None]] = []
    media_players: list[str] = []
    all_select_ids: set[str] = set()
    labeled_excluded_lights: set[str] = set()

    # Pass 1: collect select entities (gradient detection), illuminance sensors by device,
    # and group occupancy sensors by device_id so multi-zone mmWave devices can auto-route
    # named zones (e.g. `Küche`, `Esszimmer`, `Wohnzimmer`) and suppress global sensors (`complete`).
    occ_by_device: dict[
        str, list[tuple[Any, Any | None, set[str], set[str], set[str]]]
    ] = {}
    lux_by_device: dict[str, list[str]] = {}
    for entry in entity_reg.entities.values():
        if entry.disabled_by is not None:
            continue
        if entry.domain == "select":
            all_select_ids.add(entry.entity_id)
            continue
        if entry.hidden_by is not None or entry.platform == DOMAIN:
            continue
        if entry.domain == "binary_sensor" and entry.device_id:
            state = hass.states.get(entry.entity_id)
            if _get_dev_class(entry, state) in OCCUPANCY_DEVICE_CLASSES:
                ent_tags = _resolve_entity_only_tags(entry)
                if ent_tags & LABEL_TV_ALIASES:
                    continue
                routed_areas, raw_room_tokens = parse_room_tag_targets(
                    ent_tags, area_token_map
                )
                occ_by_device.setdefault(entry.device_id, []).append(
                    (entry, state, ent_tags, routed_areas, raw_room_tokens)
                )
        elif entry.domain == "sensor" and entry.device_id:
            state = hass.states.get(entry.entity_id)
            if _get_dev_class(entry, state) == SensorDeviceClass.ILLUMINANCE:
                ent_tags = _resolve_entity_only_tags(entry)
                if not (ent_tags & LABEL_EXCLUDE_ALIASES):
                    lux_by_device.setdefault(entry.device_id, []).append(
                        entry.entity_id
                    )

    # Identify multi-zone devices & exact area-name matched zones (zero-click FP2/LD2450!)
    device_multi_zone_split: dict[str, bool] = {}
    device_has_explicit_in_target: dict[str, bool] = {}
    name_matched_areas_by_entity: dict[str, set[str]] = {}
    for dev_id, items in occ_by_device.items():
        if len(items) <= 1:
            device_multi_zone_split[dev_id] = False
            device_has_explicit_in_target[dev_id] = False
            continue

        dev_entry = _get_device(dev_id)
        has_other_area = False
        has_entity_ignore = False
        has_explicit_in_target = False
        for item_entry, item_state, ent_tags, routed_areas, raw_room_tokens in items:
            if ent_tags & LABEL_EXCLUDE_ALIASES:
                has_entity_ignore = True
                continue
            name_areas: set[str] = set()
            if item_entry.area_id is None and not raw_room_tokens:
                name_areas = _match_zone_name_to_areas(
                    item_entry, dev_entry, item_state, area_token_map
                )
                if name_areas:
                    name_matched_areas_by_entity[item_entry.entity_id] = name_areas

            if item_entry.area_id is not None and item_entry.area_id not in target_areas:
                has_other_area = True
            if raw_room_tokens and not (routed_areas & target_areas):
                has_other_area = True
            if name_areas and not (name_areas & target_areas):
                has_other_area = True
            if (
                item_entry.area_id in target_areas
                or bool(routed_areas & target_areas)
                or bool(name_areas & target_areas)
                or bool(ent_tags & LABEL_INCLUDE_ALIASES)
            ):
                has_explicit_in_target = True

        device_has_explicit_in_target[dev_id] = has_explicit_in_target
        device_multi_zone_split[dev_id] = (
            has_other_area or has_entity_ignore or has_explicit_in_target
        )

    # Pass 2: discover matching sensors, doors, lux, lights, and media players
    for entry in entity_reg.entities.values():
        if entry.disabled_by is not None or entry.hidden_by is not None:
            continue
        if entry.platform == DOMAIN:
            # Never auto-discover our own diagnostic/control entities!
            continue

        ent_tags = _resolve_entity_only_tags(entry)
        routed_areas, raw_room_tokens = parse_room_tag_targets(
            ent_tags, area_token_map
        )
        name_matched_areas = name_matched_areas_by_entity.get(entry.entity_id, set())
        explicit_area_match = entry.area_id in target_areas
        routed_match = bool(routed_areas & target_areas)
        name_match = bool(name_matched_areas & target_areas)
        inherited_area_match = (
            entry.area_id is None and entry.device_id in device_ids_in_areas
        )

        # Fast-path skip before touching state/device registry for unrelated entities
        if not (
            explicit_area_match
            or inherited_area_match
            or routed_match
            or name_match
        ):
            continue

        state = hass.states.get(entry.entity_id)
        dev_class = _get_dev_class(entry, state)

        # For occupancy zones, `lumina_room_<area>` or exact zone-to-area name match
        # routes the zone to its own room instead of bleeding into the device's host room!
        if entry.domain == "binary_sensor" and dev_class in OCCUPANCY_DEVICE_CLASSES:
            if raw_room_tokens and not (explicit_area_match or routed_match):
                continue
            if (
                name_matched_areas
                and not (explicit_area_match or routed_match or name_match)
            ):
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

        friendly_name = (
            entry.name
            or entry.original_name
            or (state.attributes.get("friendly_name", "") if state else "")
            or ""
        )

        if (
            entry.domain in ("media_player", "remote", "binary_sensor")
            and bool(tags & LABEL_TV_ALIASES)
        ):
            media_players.append(entry.entity_id)
            continue

        if entry.domain == "binary_sensor":
            if dev_class in OCCUPANCY_DEVICE_CLASSES:
                is_explicit_for_target = (
                    explicit_area_match
                    or routed_match
                    or name_match
                    or bool(tags & LABEL_INCLUDE_ALIASES)
                )
                dev_id = entry.device_id
                if (
                    dev_id
                    and device_multi_zone_split.get(dev_id, False)
                    and not is_explicit_for_target
                ):
                    siblings = [
                        (s_entry, s_state)
                        for s_entry, s_state, _, _, _ in occ_by_device.get(dev_id, ())
                        if s_entry.entity_id != entry.entity_id
                    ]
                    if device_has_explicit_in_target.get(
                        dev_id, False
                    ) or _is_global_mmwave_entity(entry, siblings, state):
                        suppressed_occupancy.append(entry.entity_id)
                        continue
                occupancy_candidates.append((entry, state, is_explicit_for_target))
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

    # De-clutter redundant raw moving_target / still_target sub-entities when the same
    # radar device already provides a real occupancy/presence/zone sensor in this room.
    candidates_by_device: dict[str, list[tuple[Any, Any | None, bool]]] = {}
    occupancy: list[str] = []
    contributing_mmwave_devices: set[str] = set()
    for cand_entry, cand_state, is_explicit in occupancy_candidates:
        if cand_entry.device_id:
            candidates_by_device.setdefault(cand_entry.device_id, []).append(
                (cand_entry, cand_state, is_explicit)
            )
        else:
            occupancy.append(cand_entry.entity_id)

    for dev_id, dev_cands in candidates_by_device.items():
        has_non_raw = any(
            not _is_raw_radar_target(c_entry, c_state)
            for c_entry, c_state, _ in dev_cands
        )
        for c_entry, c_state, is_explicit in dev_cands:
            if (
                has_non_raw
                and not is_explicit
                and _is_raw_radar_target(c_entry, c_state)
            ):
                suppressed_occupancy.append(c_entry.entity_id)
                continue
            occupancy.append(c_entry.entity_id)
            if device_multi_zone_split.get(dev_id, False):
                contributing_mmwave_devices.add(dev_id)

    # If this room has no local illuminance sensor, borrow the illuminance sensor from
    # a multi-zone mmWave device that actively monitors this room (e.g. FP2 light sensor).
    if not illuminance and contributing_mmwave_devices:
        for dev_id in sorted(contributing_mmwave_devices):
            dev_entry = _get_device(dev_id)
            dev_tags = (
                resolve_entity_tags(hass, dev_entry)
                if dev_entry is not None
                else set()
            )
            if dev_tags & LABEL_EXCLUDE_ALIASES:
                continue
            illuminance.extend(lux_by_device.get(dev_id, ()))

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
    tv_off: list[str] = []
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

        area_blocks_tv = bool(area_tags & LABEL_NO_TV_ALIASES) and not bool(
            tags & LABEL_ALLOW_TV_ALIASES
        )
        blocks_tv = bool(tags & LABEL_NO_TV_ALIASES) or area_blocks_tv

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
        if blocks_tv:
            tv_off.append(eid)
            reason_notes.append("no-tv")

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
            if only_eid in tv_off:
                extra.append("no-tv")
            reasons[only_eid] = f"primary ({', '.join(extra)})"

    all_excluded = sorted(excluded | labeled_excluded_lights)
    area_night_lock = any(
        bool(tags & LABEL_NIGHT_LOCK_ALIASES)
        for tags in area_tags_by_id.values()
    )
    area_no_faker = any(
        bool(tags & LABEL_NO_FAKER_ALIASES)
        for tags in area_tags_by_id.values()
    )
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
        tv_off_lights=tuple(sorted(set(tv_off))),
        only_moods_by_light=only_moods_map,
        blocked_moods_by_light=blocked_moods_map,
        suppressed_occupancy_sensors=tuple(sorted(set(suppressed_occupancy))),
        light_reasons=reasons,
        area_night_lock=area_night_lock,
        area_no_faker=area_no_faker,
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
