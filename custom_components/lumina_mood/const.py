"""Constants for the Lumina Mood integration."""

from __future__ import annotations

DOMAIN = "lumina_mood"
VERSION = "0.11.0"
FRONTEND_SCRIPT_URL = f"/{DOMAIN}/lumina-mood-card.js"
FRONTEND_SCRIPT_VERSIONED_URL = f"{FRONTEND_SCRIPT_URL}?v={VERSION}"
WS_TYPE_GET_ROOMS = f"{DOMAIN}/get_rooms"

# Config & option keys
CONF_ENTRY_TYPE = "entry_type"
ENTRY_TYPE_ROOM = "room"
ENTRY_TYPE_HUB = "hub"
HUB_UNIQUE_ID = "lumina_home_hub"
DEFAULT_HUB_NAME = "Lumina Home"
CONF_EXTRA_EMERGENCY_LIGHTS = "extra_emergency_lights"
CONF_EMERGENCY_ALL_HA_LIGHTS = "emergency_all_ha_lights"
CONF_FAKER_EXCLUDED_AREAS = "faker_excluded_areas"
CONF_AREA_ID = "area_id"
CONF_AREA_IDS = "area_ids"
CONF_NAME = "name"
CONF_OCCUPANCY_SENSORS = "occupancy_sensors"
CONF_DOOR_SENSORS = "door_sensors"
CONF_ILLUMINANCE_SENSORS = "illuminance_sensors"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_MEDIA_PLAYERS = "media_players"
CONF_PRIMARY_LIGHTS = "primary_lights"
CONF_SECONDARY_LIGHTS = "secondary_lights"
CONF_ACCENT_LIGHTS = "accent_lights"
CONF_EXCLUDED_LIGHTS = "excluded_lights"
CONF_TV_OFF_LIGHTS = "tv_off_lights"
CONF_AUTO_DISCOVER = "auto_discover"

# Home Assistant Label (tag) names/IDs recognized for zero-click light/sensor tagging
LABEL_PRIMARY_ALIASES: frozenset[str] = frozenset({"lumina_primary", "primary"})
LABEL_SECONDARY_ALIASES: frozenset[str] = frozenset(
    {"lumina_secondary", "secondary", "lumina_ambient"}
)
LABEL_ACCENT_ALIASES: frozenset[str] = frozenset({"lumina_accent", "accent"})
LABEL_NO_NIGHT_ALIASES: frozenset[str] = frozenset(
    {"lumina_no_night", "lumina_day_only", "no_night", "day_only"}
)
LABEL_ALLOW_NIGHT_ALIASES: frozenset[str] = frozenset(
    {"lumina_allow_night", "allow_night"}
)
LABEL_NIGHT_LOCK_ALIASES: frozenset[str] = frozenset(
    {
        "lumina_night_lock",
        "night_lock",
        "lumina_independent_night",
        "independent_night",
        "lumina_sleep_lock",
        "sleep_lock",
    }
)
LABEL_NO_FAKER_ALIASES: frozenset[str] = frozenset(
    {"lumina_no_faker", "no_faker", "virtual"}
)
LABEL_NO_TV_ALIASES: frozenset[str] = frozenset(
    {"lumina_no_tv", "no_tv", "lumina_off_on_tv", "off_on_tv", "lumina_tv_off", "tv_off"}
)
LABEL_ALLOW_TV_ALIASES: frozenset[str] = frozenset({"lumina_allow_tv", "allow_tv"})
LABEL_TV_ALIASES: frozenset[str] = frozenset({"lumina_tv", "tv_sensor"})
TV_ON_STATES: frozenset[str] = frozenset({"on", "playing", "paused", "buffering", "idle"})
LABEL_ONLY_MOOD_PREFIXES: tuple[str, ...] = ("lumina_only_", "only_")
LABEL_NO_MOOD_PREFIXES: tuple[str, ...] = ("lumina_no_", "no_")
LABEL_ROOM_PREFIXES: tuple[str, ...] = ("lumina_room_", "lumina_area_")
LABEL_INCLUDE_ALIASES: frozenset[str] = frozenset(
    {"lumina_include", "lumina_occupancy"}
)
LABEL_EXCLUDE_ALIASES: frozenset[str] = frozenset(
    {"lumina_exclude", "lumina_ignore", "lumina_skip"}
)

# Moods
MOOD_AUTO = "auto"
MOOD_DAY = "day"
MOOD_FOCUS = "focus"
MOOD_RELAX = "relax"
MOOD_NIGHT = "night"
MOOD_MOVIE = "movie"
MOOD_DINNER = "dinner"
MOOD_COOK = "cook"
MOOD_CLEAN = "clean"
MOOD_PARTY = "party"

MOODS_LIST: list[str] = [
    MOOD_AUTO,
    MOOD_DAY,
    MOOD_FOCUS,
    MOOD_RELAX,
    MOOD_NIGHT,
    MOOD_MOVIE,
    MOOD_DINNER,
    MOOD_COOK,
    MOOD_CLEAN,
    MOOD_PARTY,
]

# Room states
STATE_OFF = "off"
STATE_ON = "on"
STATE_COOLDOWN = "cooldown"
STATE_SUPPRESSED_DAYLIGHT = "suppressed_daylight"
STATE_MANUAL_OVERRIDE = "manual_override"
STATE_SNOOZED = "snoozed"
STATE_EMERGENCY = "emergency"
STATE_FAKER = "faker"

# Central hub statuses
HUB_STATUS_NORMAL = "normal"
HUB_STATUS_NIGHT = "night"
HUB_STATUS_EMERGENCY = "emergency"
HUB_STATUS_FAKER = "faker"
HUB_STATUS_PAUSED = "paused"

# Default timing & daylight tuning (zero-click sane defaults)
DEFAULT_OCCUPANCY_HOLD_SECONDS = 60
DEFAULT_COOLDOWN_SECONDS = 30
DEFAULT_DARK_THRESHOLD_LUX = 60.0
DEFAULT_BRIGHT_THRESHOLD_LUX = 180.0
DEFAULT_MIN_ON_DWELL_MINUTES = 10
DEFAULT_BRIGHT_STABLE_SECONDS = 90
DEFAULT_DARK_STABLE_SECONDS = 35
DEFAULT_SNOOZE_MINUTES = 60
DEFAULT_MANUAL_OVERRIDE_SECONDS = 1800
DEFAULT_TRANSITION_SECONDS = 2.5
DEFAULT_HARVEST_TRANSITION_SECONDS = 6.0
DEFAULT_CIRCADIAN_TICK_SECONDS = 60
DEFAULT_SELF_ILLUM_MEASURE_DELAY_SECONDS = 5.0
DEFAULT_HARVEST_BRIGHTNESS_DEADBAND = 7  # percentage points
DEFAULT_HARVEST_MIN_INTERVAL_SECONDS = 30.0

# Services
SERVICE_SET_MOOD = "set_mood"
SERVICE_SNOOZE = "snooze"
SERVICE_RESUME_AUTO = "resume_auto"
SERVICE_RECALIBRATE = "recalibrate"
SERVICE_SET_NIGHT_MODE = "set_night_mode"
SERVICE_SET_EMERGENCY = "set_emergency"
SERVICE_SET_FAKER_MODE = "set_faker_mode"

# Storage
STORAGE_VERSION = 1
STORAGE_KEY_PREFIX = f"{DOMAIN}_calibration"

# Events
EVENT_STATE_CHANGED = f"{DOMAIN}_event"

# Home Assistant built-in entities
SUN_ENTITY_ID = "sun.sun"

# Curated Hue / Zigbee gradient scene palettes
GRADIENT_RANDOM = "RANDOM"

DAY_GRADIENTS: list[str] = [
    "beginnings",
    "first_light",
    "horizon",
    "valley_dawn",
    "sunday_morning",
    "spring_blossom",
    "midsummer_sun",
    "ocean_dawn",
    "mountain_breeze",
    "lake_mist",
]

RELAX_GRADIENTS: list[str] = [
    "savanna_sunset",
    "golden_pond",
    "sundown",
    "autumn_gold",
    "amber_bloom",
    "tropical_twilight",
    "painted_sky",
    "orange_fields",
    "honolulu",
    "palm_beach",
]

NIGHT_GRADIENTS: list[str] = [
    "starlight",
    "moonlight",
    "galaxy",
    "nebula",
    "silent_night",
    "arctic_aurora",
    "midwinter",
    "winter_mountain",
    "lake_placid",
]

MOVIE_GRADIENTS: list[str] = [
    "galaxy",
    "nebula",
    "moonlight",
    "blue_planet",
    "soho",
    "tyrell",
    "disturbia",
    "hal",
    "blood moon",
]

DINNER_GRADIENTS: list[str] = [
    "golden_pond",
    "savanna_sunset",
    "amber_bloom",
    "ruby_romance",
    "city_of_love",
    "promise",
    "scarlet_dream",
    "golden_star",
]

PARTY_GRADIENTS: list[str] = [
    "miami",
    "rio",
    "ibiza",
    "tokyo",
    "osaka",
    "vapor_wave",
    "colour_burst",
    "festive_fun",
    "motown",
    "cancun",
    "glitz_and_glam",
]

GRADIENT_ALL: list[str] = sorted(
    set(
        DAY_GRADIENTS
        + RELAX_GRADIENTS
        + NIGHT_GRADIENTS
        + MOVIE_GRADIENTS
        + DINNER_GRADIENTS
        + PARTY_GRADIENTS
        + [
            "blossom",
            "crocus",
            "precious",
            "narcissa",
            "sunflare",
            "emerald_flutter",
            "memento",
            "resplendent",
            "lovebirds",
            "smitten",
            "runy_glow",
            "chinatown",
            "fairfax",
            "blue_lagoon",
            "frosty_dawn",
            "emerald_isle",
            "spring_lake",
            "lily",
            "winter_beauty",
            "forest_adventure",
            "magneto",
            "under_the_tree",
            "rosy_sparkle",
            "crystalline",
        ]
    )
)
