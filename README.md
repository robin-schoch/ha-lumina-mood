# Lumina Mood

Zero-click, weather-immune adaptive room lighting for Home Assistant.

Pick one or more Home Assistant **Areas** (e.g., `Living Room`, or `Kitchen` + `Dining Room` for an open-plan space), click **Submit**, and walk away. Lumina Mood automatically discovers and merges your occupancy/presence sensors, illuminance sensors, lights (automatically classified into Primary, Ambient, and Gradient/Accent), TVs, and weather context—and keeps your spaces effortlessly lit without ever flickering when clouds pass by.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=robin-schoch&repository=ha-lumina-mood&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lumina_mood)

---

## How It Works

### System Architecture

```mermaid
flowchart LR
    subgraph HA["Home Assistant Area(s) — Single Room or Open-Plan Multi-Area"]
        OCC["Occupancy / Motion / mmWave"]
        DOOR["Door Contact Sensors (Entry Trigger)"]
        LUX["Illuminance Sensors (lx)"]
        SUN["sun.sun + Best weather.*"]
        TV["TV / Video Media Players"]
        LIGHTS["Area Lights + HA Labels + Gradient Selects"]
    end

    subgraph CORE["Lumina Mood RoomController"]
        DISC["Area Discovery & Light Classifier"]
        DAY["Weather-Immune Daylight Engine"]
        CIRC["Circadian & Mood Resolver"]
        SM["Room State Machine & Manual Override Guard"]
    end

    subgraph EXEC["Shared Execution Layer"]
        ARB["LightArbitrator (Multi-Room Ref-Counting + Context Tracking)"]
        ENG["Capability-Aware LightEngine (Kelvin / RGB / Dimmer / Gradient)"]
    end

    OCC --> SM
    DOOR -->|"Open only (off -> on)"| SM
    LUX --> DAY
    SUN --> DAY
    TV -->|"Video after dusk"| CIRC
    LIGHTS --> DISC

    DISC -->|"Primary / Secondary / Accent"| ENG
    DAY -->|"Sufficient? + Harvesting Scale"| SM
    CIRC -->|"MoodProfile"| SM
    SM -->|"Profile / Cooldown / Off"| ENG
    ENG <-->|"Claims & HA Context IDs"| ARB
    ENG -->|"light.turn_on / off + select.select_option"| LIGHTS
    LIGHTS -.->|"External wall-switch / app edit"| SM
```

---

### How Lights Are Auto-Classified (HA Labels + Auto Heuristics)

When you pick one or more Areas, Lumina inspects every enabled `light.*` entity (skipping HA light groups whose child bulbs are already in the Area so bulbs aren't double-controlled). You can override any light or sensor directly using **Home Assistant Labels** (tags):

| Home Assistant Label (Tag) | Effect |
| --- | --- |
| `lumina_primary` *(or `primary`)* | Assigns light to **Primary** (main/ceiling) |
| `lumina_secondary` *(or `secondary` / `lumina_ambient`)* | Assigns light to **Secondary** (lamp/ambient) |
| `lumina_accent` *(or `accent`)* | Assigns light to **Accent** (gradient/mood strip) |
| `lumina_only_<mood>` *(or `only_<mood>`)* | Light is **ONLY ON** during the listed mood(s)—combine multiple! Example: tag a kitchen under-cabinet light `lumina_only_cook` + `lumina_only_clean` so it stays OFF during normal `auto`/`dinner`/`relax` and turns ON only when cooking or cleaning |
| `lumina_no_<mood>` *(or `no_<mood>`)* | Forces a light **OFF** in a specific mood (e.g. `lumina_no_movie`, `lumina_no_dinner`, `lumina_no_night`) |
| `lumina_no_night` *(or `lumina_day_only` / `no_night` / `day_only`)* | **Guaranteed OFF** during `night` mood and late-night `auto` (23:00–05:30). Works on individual lights, devices, **or an entire HA Area** (e.g. tag `Bedroom` so no bedroom lights turn on at night!) |
| `lumina_allow_night` *(or `allow_night`)* | Opt-in escape hatch for a single gentle nightlight inside an Area tagged `lumina_no_night` |
| `lumina_no_tv` *(or `no_tv` / `off_on_tv` / `lumina_off_on_tv` / `tv_off`)* | Forces a light **OFF anytime the room's TV is ON** (`on`, `playing`, `paused`, `buffering`, or `idle`), in **any mood** and even when Auto Movie Mode is off—preventing glare without disabling ambient lamps |
| `lumina_allow_tv` *(or `allow_tv`)* | Opt-in escape hatch for a lamp/bias light inside an Area tagged `lumina_no_tv` |
| `lumina_tv` *(or `tv_sensor`)* | Marks any `media_player`, `remote`, or `binary_sensor` as a room TV display trigger (useful for custom names or power sensors) |
| `lumina_night_lock` *(or `night_lock` / `lumina_independent_night` / `independent_night` / `lumina_sleep_lock` / `sleep_lock`)* | Protects an Area (such as a bedroom) from being woken when whole-home Night Mode turns off, `Home Mood` changes, `All Lights` turns on, or broadcast `set_mood` runs—leaving the room in `night` until changed directly on the room |
| `lumina_ignore` *(or `lumina_exclude` / `lumina_skip`)* | Excludes any **light or sensor** (e.g. a balcony door) from Lumina Mood |

Labels work on individual entities, parent devices, **and entire Home Assistant Areas**, and Lumina re-syncs automatically (~2s) whenever you edit a label!

```mermaid
flowchart TD
    START["Discovered light.* in Area(s)"] --> CHECK_IGN{"Has HA Label\nlumina_ignore / lumina_exclude?"}
    CHECK_IGN -->|"Yes"| SKIP["Excluded\n(Lumina will not touch it)"]
    CHECK_IGN -->|"No"| CHECK_LBL{"Has HA Label\nlumina_primary / secondary / accent?"}
    CHECK_LBL -->|"Yes"| LABELED["Assigned Role from HA Label\n(highest priority!)"]
    CHECK_LBL -->|"No"| CHECK_GRAD{"Has matching\nselect.{light}_gradient_scene?"}
    CHECK_GRAD -->|"Yes (Hue / Zigbee gradient)"| ACCENT["Accent Light\n(Gradient scenes + colorful ambient)"]
    CHECK_GRAD -->|"No"| CHECK_ACC{"Entity ID or name contains:\ngradient, strip, lightstrip, accent,\nbacklight, ambient, play, signe,\ntube, neon, led, cabinet?"}
    CHECK_ACC -->|"Yes"| ACCENT
    CHECK_ACC -->|"No"| CHECK_SEC{"Entity ID or name contains:\nlamp, table, floor, desk, bedside,\nnightstand, sconce, wall, shelf,\nmood, corner, reading, iris, bloom, go?"}
    CHECK_SEC -->|"Yes"| SECONDARY["Secondary Light\n(Soft ambient & lamps)"]
    CHECK_SEC -->|"No"| PRIMARY["Primary Light\n(Main / ceiling illumination)"]

    ACCENT --> SINGLE{"Only 1 light\nin entire Area?"}
    SECONDARY --> SINGLE
    PRIMARY --> DONE["Ready to control"]
    LABELED --> DONE
    SINGLE -->|"Yes"| PROMOTE["Promote to Primary\n(so single-bulb rooms always light up)"]
    SINGLE -->|"No"| DONE
    PROMOTE --> DONE
```

> **Inspect live on the Device Page**: Every room exposes two diagnostic sensors—**Managed Lights** (shows every Primary / Secondary / Accent / Excluded light and *why* it was classified that way) and **Active Sensors** (shows every occupancy, door entry, lux, TV, and weather sensor in use). You can also inspect or override anything in **Configure** (Options Flow).

### Instant Door Entry Triggers

Door contact sensors (`device_class: door`) in your selected Area(s) are automatically discovered as **entry-only triggers**:
- **Door opens (`off` → `on`)**: Turns lights on **instantly** (faster than PIR/mmWave wake-up) when dark. If no occupancy sensor fires yet, starts the Occupancy Hold timer so lights still turn cleanly back off if you didn't stay in the room.
- **Door closes (`on` → `off`)**: Intentionally **ignored** (never turns lights off on close, because closing often means you just walked in and shut the door behind you).
- **Skip a specific door** (e.g., balcony/terrace door): Tag it with HA Label `lumina_ignore`, toggle **Door Entry Trigger** off for that room, or remove it in **Configure**.

---

### Weather-Immune Daylight Pipeline (Zero Cloud Flickering)

```mermaid
flowchart LR
    RAW["Raw Indoor Lux"] --> SUB["Subtract Learned Self-Illumination\n(estimated_light_lux * active_brightness)"]
    CAL["Auto-Calibration\n(measures delta 5s after ON/OFF,\nsaved across restarts)"] -.-> SUB

    SUB --> NAT["Estimated Natural Lux"]
    NAT --> EMA["Asymmetric EMA Filter\n(tau_up = 45s, tau_down = 25s)"]
    NAT --> VAR["15-min Rolling Variability\n+ Cloudy/Partly-Cloudy Detector"]

    SUN_E["Sun Elevation\n(smooth -6 deg to +25 deg)"] --> PRIOR["Smooth Sky Prior"]
    WTH["Weather Cloud Coverage\n(10-min low-pass filter,\nNEVER immediate!)"] --> PRIOR

    EMA --> SCHMITT["Adaptive Schmitt Trigger\nDark: 60 lx | Bright: 180 lx * (1 + 0.35 * var)"]
    VAR -->|"Widens bright threshold &\nextends hold timer"| SCHMITT
    PRIOR -->|"Fallback when no lux sensor\n+ daylight score"| SCHMITT

    SCHMITT --> DWELL["Min On-Dwell (10 min)\n& Stability Hold Timers"]
    DWELL -->|"Suppressed / Active"| OUT["RoomController"]
    EMA --> HARV["Daylight Harvesting\n(smooth 35%..100% dim scale)"] --> OUT
```

---

### Room Lighting State Machine

```mermaid
stateDiagram-v2
    [*] --> off
    off --> on: Occupancy ON & Dark
    off --> suppressed_daylight: Occupancy ON & Bright Daylight
    suppressed_daylight --> on: Sustained Darkness
    suppressed_daylight --> off: Occupancy OFF

    on --> cooldown: Occupancy OFF + Hold Timer expires
    cooldown --> on: Occupancy re-detected
    cooldown --> off: Cooldown Timer expires

    on --> suppressed_daylight: Sustained Bright Sun (after Dwell)
    on --> manual_override: Human wall-switch / app edit
    suppressed_daylight --> manual_override: Human turns light ON
    manual_override --> off: Room vacates (Hold expires)
    manual_override --> on: Resume Auto / Mood Change

    on --> snoozed: Snooze button / service
    off --> snoozed: Snooze button / service
    snoozed --> off: Snooze expires (unoccupied)
    snoozed --> on: Snooze expires / Resume Auto (occupied & dark)
```

---

## Why Lumina Mood?

### 1. Truly Zero-Click Setup
- **1-Step Room or Open-Plan Zone Setup**: Pick one or more Home Assistant Areas (e.g., `Kitchen` + `Dining Room` in one controller) → click **Submit**. Done.
- **Auto-Discovery Across Areas**: Automatically finds and merges occupancy/motion/presence sensors (logical OR across all selected areas, including mmWave sensors), illuminance sensors (median reading), lights, Hue/Zigbee gradient `select.*_gradient_scene` strips, and TVs.
- **Multi-Zone mmWave Ready (Aqara FP2, Everything Presence, ESPHome LD2450)**:
  - **Zero-click zone matching**: Name your zones after your Home Assistant Areas (e.g., `Küche`, `Esszimmer`, `Wohnzimmer`) and Lumina automatically routes each zone to its matching room—even when the physical sensor lives in one Area!
  - **Or use HA Entity Areas / Labels**: Set each zone's own Entity Area in HA (**Entity Settings → turn off "Use device area" → pick Area**), or tag zones with `lumina_room_<area>` (combinable if one zone or lux sensor feeds multiple rooms!).
  - **Zero cross-room bleed**: Lumina automatically suppresses whole-radar aggregate sensors (`complete`, `presence`, `occupancy`, `presence_sensor_1`, `moving_target`, `still_target`) whenever a device's zones span multiple rooms—and automatically shares the mmWave device's lux sensor as a fallback for monitored rooms that don't have their own!
- **Automatic Light Roles**: Classifies lights into **Primary** (ceiling/main), **Secondary** (lamps/ambient), and **Accent** (gradient/LED strips) automatically—with optional Options Flow overrides whenever you want custom grouping.
- **Dynamic Sync**: Add a new bulb, sensor, or HA Label and Lumina picks it up automatically within seconds.
- **Active Out of the Box**: Automation, Daylight Control, Daylight Harvesting, and Circadian `Auto` mood are enabled immediately on setup.

### 2. Weather-Immune Daylight Engine (Zero Cloud Flickering)
Traditional lux + weather automations turn lights on and off whenever clouds pass or weather APIs fluctuate. Lumina Mood eliminates all five root causes:

1. **Automatic Self-Illumination Calibration**: Learns how many lux your room's own artificial lights add to your indoor illuminance sensor and subtracts it continuously (`Effective Natural Lux`), eliminating the classic "lights turn on → lux spikes → lights turn off" feedback loop.
2. **Smooth Continuous Sensor Fusion**: Replaces cliff-edge sun/cloud thresholds with a smooth solar elevation curve and a 10-minute low-pass filtered cloud attenuation factor. Weather updates **never** force immediate light toggles.
3. **Adaptive Weather-Aware Hysteresis**: Uses a wide Schmitt trigger (`60 lx` dark / `180 lx` bright) that automatically widens further and extends stability hold timers during variable or partly-cloudy weather.
4. **Minimum On-Dwell Lockout**: Once lights turn on due to clouds/darkness while a room is occupied, they stay comfortably on for at least 10 minutes (unless sustained full sunshine returns).
5. **Continuous Daylight Harvesting**: Smoothly scales brightness across overcast twilight instead of harshly snapping lights off and on—and works gracefully even in rooms without a lux sensor using the smooth solar/weather prior.

### 3. Circadian Auto-Mood & Curated Moods
- **`auto` (Default)**: Continuous circadian curve from crisp daylight (`4000K`) through golden hour (`2700K`) to warm evening (`2350K`) and gentle midnight nightlight (`2100K`, low glare).
- **Explicit Moods**: `day`, `focus`, `relax`, `night`, `movie`, `dinner`, `cook`, `clean`, `party`—each with distinct color temperature, brightness balance across roles, and curated gradient palettes.
- **Capability-Aware**: Automatically uses `color_temp_kelvin` for tunable white bulbs, `rgb_color` for RGB-only bulbs, brightness-only for dimmers, plain on/off for relays, and safe gradient scene selection for Hue/Zigbee gradient strips.
- **Auto Movie Mode & TV Glare Suppression**: Automatically dims to `movie` mood when a TV in the Area plays video—or runs live-TV/IPTV apps like **Init7 (`TV7`)**, Zattoo, Blue TV, or smart TVs reporting `on`—after dusk, and restores your previous mood when paused/stopped or back on the home screen. Tag glare-prone lights with **`lumina_no_tv`** *(or pick them under **Configure → Lights to Turn Off When TV Is On**)* to keep them strictly OFF anytime the TV is ON, regardless of mood or time of day.

### 4. Central Home Controller (Whole-Apartment Control)
Add the **Central Home Controller** (`Lumina Home` — auto-discovered in **Settings → Devices & Services** as soon as you have a room, or via **Add Integration → Lumina Mood → Central Home Controller**):
- **Night Mode (`switch.lumina_home_night_mode`)**: Switches your entire apartment to `night` mood in one tap (respecting bedroom/light `lumina_no_night` labels) and automatically remembers & restores each room's previous mood when turned off.
- **Bedroom Night Lock (`switch.<room>_night_lock` or Area label `lumina_night_lock`)**: When enabled on a room that is currently in `night` mood, turning off whole-home Night Mode, changing `Home Mood`, toggling `All Lights` on, or broadcasting `lumina_mood.set_mood` leaves that room safely in `night` until you explicitly change that room's mood (e.g., via a bedside Zigbee button). Auto Movie never overrides `night` mood, and Emergency Mode still overrides Night Lock for safety.
- **Emergency Mode (`switch.lumina_home_emergency_mode`)**: Blasts **100% brightness / 5000K pure white** on **every light in every room** (ignoring occupancy, daylight, night labels, snooze, manual override, and paused automation) — plus optional extra lights or all HA lights in Configure. Turn it off to smoothly restore normal automation.
- **Whole-Home Controls**: `Home Mood` selector, `All Lights` switch, `All Automation` master switch, `Resume Auto (All Rooms)` button, plus live `Home Status`, `Controlled Rooms`, and `Any Room Occupied` diagnostics.

### 5. Human-First & Multi-Room Safe
- **Never Fights You**: Tracks Lumina-originated Home Assistant `Context` IDs. Flip a wall switch or adjust brightness manually and Lumina enters `Manual Override` until the room vacates (or you tap **Resume Auto**).
- **Shared-Light Reference Counting**: Multiple rooms sharing a hallway/open-plan light coordinate through a race-free `LightArbitrator`—shared lights only turn off when the last room releases them.

---

## Built-In Dashboard Card (Zero-Click)

Lumina Mood ships with its own Lovelace card (`custom:lumina-mood-card`) and visual editor—automatically registered with Home Assistant's frontend. **No `/local/` file copy, no manual resource URL, and no YAML entity lists required.**

1. Open any dashboard → **Edit Dashboard** → **+ Add Card**.
2. Search for **Lumina Mood** and click it. Done! All rooms and your Central Home Controller appear automatically via the `lumina_mood/get_rooms` WebSocket API.

### Card Modes & Visual Editor Options

- **All Rooms + Home Bar** *(default)*: Whole-home action strip (`Night Mode`, `Home Mood`, `All Lights`, `All Auto`, `Resume All`, and 2-tap `Emergency 100%`) plus responsive pastel-accented room cards with smart filter pills (`All`, `Lit`, `Occupied`, and auto-shown `Attention`).
- **Single Room**: Compact card for one specific room (ideal inside room tabs or sidebars).
- **Home Controls Bar Only**: Standalone whole-home Night Mode / Mood / Emergency strip.
- **Visual Styles**: `Lumina Vivid` (default color-coded top stripe + soft pastel tint matching modern overview dashboards, with full dark mode) or `Home Assistant Native` (follows your HA theme directly).
- **Mood Control**: Compact dropdown with live circadian Kelvin *(default)* or 1-tap mood chips.
- **Expandable Details & Tuning Drawer**: Clickable per-light role chips (`[P]`/`[S]`/`[A]`), quick actions (`Previous`, `Snooze 1h`, `Resume`, `Recalibrate`), behavior switches, tuning numbers, and daylight diagnostics—closed by default to keep your main dashboard calm.

Minimal YAML examples (all optional — `{}` works out of the box):

```yaml
# Zero-config: auto-discovers every room + Central Hub
type: custom:lumina-mood-card
```

```yaml
# Single room with quick mood chips
type: custom:lumina-mood-card
layout: room
room: <entry_id_or_room_name>
mood_style: chips
```

```yaml
# Standalone whole-home bar in native HA theme
type: custom:lumina-mood-card
layout: hub
style: native
```

---

## Installation

### Home Assistant Marketplace / HACS (One-Click)

1. Click the **Open in HACS / Marketplace** badge above, or open **Settings → Marketplace** *(or **HACS**)* → **⋮** → **Custom repositories**.
2. Add `https://github.com/robin-schoch/ha-lumina-mood` with category **Integration**.
3. Download **Lumina Mood** and restart Home Assistant.
4. Click the **Add Integration** badge above (or go to **Settings → Devices & Services → Add Integration → Lumina Mood**), pick an Area, and click **Submit**.

---

## Services

- `lumina_mood.set_mood`: Switch a room (or all rooms) to a named mood.
- `lumina_mood.set_night_mode`: Enable/disable whole-apartment Night Mode (remembers and restores each room's previous mood).
- `lumina_mood.set_emergency`: Activate/deactivate full-brightness 100% / 5000K Emergency Mode across the entire home.
- `lumina_mood.snooze`: Turn off lights and suppress automation for `minutes` (default `60`).
- `lumina_mood.resume_auto`: Clear any emergency, manual override, or snooze and immediately resume automation.
- `lumina_mood.recalibrate`: Reset the auto-learned artificial light lux offset.
