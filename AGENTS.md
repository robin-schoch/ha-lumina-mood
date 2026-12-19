# AGENTS.md — Lumina Mood

## Overview

Home Assistant Custom Component (`custom_components/lumina_mood/`) providing zero-click, weather-immune adaptive room lighting.

## Architecture

- `const.py`: Domain constants, defaults, mood names, gradient palettes.
- `moods.py`: Pure Python circadian curve and static mood profiles (zero HA runtime dependency).
- `daylight.py`: Pure Python weather-immune daylight engine with self-illumination calibration, asymmetric EMA filtering, weather-aware Schmitt trigger, minimum dwell lockout, and daylight harvesting (zero HA runtime dependency).
- `discovery.py`: Zero-click Home Assistant Area discovery and automatic primary/secondary/accent light classification.
- `light_engine.py`: Race-free `LightArbitrator` (shared-light reference counting + HA Context origin tracking) and capability-aware `LightEngine`.
- `controller.py`: `RoomController` wiring occupancy, daylight, moods, manual override detection, auto-movie, snooze, and persistent calibration storage.
- `config_flow.py`: Single-step Area config flow + optional power-user options flow.
- `frontend.py`: Idempotent static path, extra JS module registration, and `lumina_mood/get_rooms` WebSocket discovery API.
- `frontend/lumina-mood-card.js`: Zero-click, dependency-free Lovelace card (`custom:lumina-mood-card`) and visual editor (`lumina-mood-card-editor`).
- `entity.py`, `switch.py`, `select.py`, `button.py`, `number.py`, `binary_sensor.py`, `sensor.py`: HA entity platforms.

## Verification

```bash
python3 -m unittest discover -s tests -v
./scripts/integration-test.sh          # Boots real pristine HA Core (cached in ~/.cache/ha-lumina-mood)
./scripts/integration-test.sh --no-update  # Fast ~1s re-run without git fetch
python3 -m py_compile custom_components/lumina_mood/*.py
ruff check custom_components/lumina_mood tests scripts
python3 -m json.tool hacs.json >/dev/null
python3 -m json.tool custom_components/lumina_mood/manifest.json >/dev/null
python3 -m json.tool custom_components/lumina_mood/strings.json >/dev/null
python3 -m json.tool custom_components/lumina_mood/translations/en.json >/dev/null
python3 -m json.tool custom_components/lumina_mood/icons.json >/dev/null
```

## Conventions

- Keep `manifest.json` keys strictly sorted for `hassfest` (`domain`, `name`, then alphabetical).
- Keep `strings.json` and `translations/en.json` in sync.
- Weather/sun updates must NEVER bypass the daylight stability/dwell pipeline (`force_immediate=False`).
- Track VCS changes with `jj` (`jj status`, `jj diff`, `jj describe`, `jj git push`).
