# Lumina Mood

Zero-click, weather-immune adaptive room lighting for Home Assistant.

Pick a Home Assistant **Area**, click **Submit**, and walk away. Lumina Mood automatically discovers your occupancy/presence sensors, illuminance sensors, lights (automatically classified into Primary, Ambient, and Gradient/Accent), TVs, and weather context—and keeps your rooms effortlessly lit without ever flickering when clouds pass by.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=robin-schoch&repository=ha-lumina-mood&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lumina_mood)

---

## Why Lumina Mood?

### 1. Truly Zero-Click Setup
- **1-Step Room Setup**: Pick a Home Assistant Area → click **Submit**. Done.
- **Auto-Discovery**: Automatically finds occupancy/motion/presence sensors (including mmWave sensors), illuminance sensors, lights, Hue/Zigbee gradient `select.*_gradient_scene` strips, and TVs in that Area.
- **Automatic Light Roles**: Classifies lights into **Primary** (ceiling/main), **Secondary** (lamps/ambient), and **Accent** (gradient/LED strips) automatically—with optional Options Flow overrides whenever you want custom grouping.
- **Dynamic Sync**: Add a new bulb or sensor to an Area in Home Assistant and Lumina picks it up automatically.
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
- **Explicit Moods**: `day`, `focus`, `relax`, `night`, `movie`, `dinner`, `cook`, `party`—each with distinct color temperature, brightness balance across roles, and curated gradient palettes.
- **Capability-Aware**: Automatically uses `color_temp_kelvin` for tunable white bulbs, `rgb_color` for RGB-only bulbs, brightness-only for dimmers, plain on/off for relays, and safe gradient scene selection for Hue/Zigbee gradient strips.
- **Auto Movie Mode**: Automatically dims to `movie` mood when a TV in the Area plays video after dusk, and restores your previous mood when paused/stopped.

### 4. Human-First & Multi-Room Safe
- **Never Fights You**: Tracks Lumina-originated Home Assistant `Context` IDs. Flip a wall switch or adjust brightness manually and Lumina enters `Manual Override` until the room vacates (or you tap **Resume Auto**).
- **Shared-Light Reference Counting**: Multiple rooms sharing a hallway/open-plan light coordinate through a race-free `LightArbitrator`—shared lights only turn off when the last room releases them.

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
- `lumina_mood.snooze`: Turn off lights and suppress automation for `minutes` (default `60`).
- `lumina_mood.resume_auto`: Clear any manual override or snooze and immediately resume automation.
- `lumina_mood.recalibrate`: Reset the auto-learned artificial light lux offset.
