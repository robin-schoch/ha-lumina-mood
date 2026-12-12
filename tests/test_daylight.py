"""Tests for the weather-immune DaylightEngine."""

from __future__ import annotations

import importlib.util
import itertools
import sys
import types
import unittest
from pathlib import Path

# Load pure-Python package modules without importing __init__.py (which requires HA)
COMP_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "lumina_mood"


def _load_pure_modules():
    pkg_name = "lumina_mood_pure"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(COMP_DIR)]
        sys.modules[pkg_name] = pkg

    def _load(mod_name: str):
        full = f"{pkg_name}.{mod_name}"
        if full in sys.modules:
            return sys.modules[full]
        spec = importlib.util.spec_from_file_location(full, COMP_DIR / f"{mod_name}.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[full] = mod
        spec.loader.exec_module(mod)
        return mod

    const = _load("const")
    daylight = _load("daylight")
    return const, daylight


_, daylight_mod = _load_pure_modules()
DaylightConfig = daylight_mod.DaylightConfig
DaylightEngine = daylight_mod.DaylightEngine
compute_raw_weather_factor = daylight_mod.compute_raw_weather_factor
compute_solar_factor = daylight_mod.compute_solar_factor


class TestDaylightEngine(unittest.TestCase):
    """Verify weather-immunity, self-illumination subtraction, and dwell protection."""

    def test_solar_factor_is_smooth_and_bounded(self) -> None:
        self.assertEqual(compute_solar_factor(-10.0), 0.0)
        self.assertEqual(compute_solar_factor(-6.0), 0.0)
        self.assertEqual(compute_solar_factor(25.0), 1.0)
        self.assertEqual(compute_solar_factor(60.0), 1.0)
        # Strictly increasing across sunrise/morning with no cliff jumps
        vals = [compute_solar_factor(float(e)) for e in range(-6, 26)]
        for prev, nxt in itertools.pairwise(vals):
            self.assertGreaterEqual(nxt, prev)
            self.assertLess(nxt - prev, 0.08)

    def test_self_illumination_calibration_prevents_feedback_loop(self) -> None:
        """Turning lights ON spikes indoor lux, but natural lux remains dark."""
        engine = DaylightEngine(DaylightConfig(dark_threshold_lux=60, bright_threshold_lux=180))

        # Room starts dark at 40 lx, lights off
        t = 1000.0
        snap = engine.update_environment(
            now=t, raw_lux=40.0, sun_elevation=18.0, cloud_coverage=85.0, weather_condition="cloudy"
        )
        self.assertFalse(snap.sufficient)

        # Lights turn ON at 100% brightness -> indoor sensor jumps from 40 lx to 260 lx!
        engine.set_lights_state(lights_on=True, brightness_fraction=1.0, now=t)
        learned = engine.record_light_transition_calibration(
            lux_before=40.0,
            lux_after=260.0,
            brightness_before=0.0,
            brightness_after=1.0,
        )
        self.assertIsNotNone(learned)
        self.assertAlmostEqual(learned, 220.0, places=1)

        # Even 15 minutes later with sensor still reading 260 lx, lights must NOT turn off!
        for step in range(1, 20):
            t += 60.0
            snap = engine.update_environment(
                now=t, raw_lux=260.0, sun_elevation=18.0, cloud_coverage=85.0, weather_condition="cloudy"
            )
            self.assertFalse(snap.sufficient, f"False suppression at step {step}: {snap}")
            self.assertAlmostEqual(snap.natural_lux, 40.0, delta=2.0)

    def test_erratic_changing_weather_never_flickers_lights(self) -> None:
        """Simulate 25 min of wildly oscillating clouds & weather reports."""
        engine = DaylightEngine(
            DaylightConfig(
                dark_threshold_lux=60,
                bright_threshold_lux=180,
                min_on_dwell_seconds=600,
                bright_stable_seconds=90,
                dark_stable_seconds=35,
            )
        )

        # Start dark/overcast with lights ON
        t = 0.0
        snap = engine.update_environment(
            now=t, raw_lux=45.0, sun_elevation=20.0, cloud_coverage=80.0, weather_condition="cloudy"
        )
        self.assertFalse(snap.sufficient)
        engine.set_lights_state(lights_on=True, brightness_fraction=0.8, now=t)

        # Alternate weather condition and passing cloud breaks every 30s for 25 minutes
        flips = 0
        prev = snap.sufficient
        pattern = [
            (195.0, 35.0, "partlycloudy"),
            (110.0, 75.0, "cloudy"),
            (215.0, 25.0, "sunny"),
            (85.0, 90.0, "rainy"),
            (205.0, 40.0, "partlycloudy"),
            (95.0, 80.0, "cloudy"),
        ]
        for i in range(50):
            t += 30.0
            lux, clouds, cond = pattern[i % len(pattern)]
            snap = engine.update_environment(
                now=t,
                raw_lux=lux,
                sun_elevation=22.0,
                cloud_coverage=clouds,
                weather_condition=cond,
            )
            if snap.sufficient != prev:
                flips += 1
                prev = snap.sufficient

        self.assertEqual(flips, 0, f"Lights flickered {flips} times during changing weather!")

    def test_dwell_holds_lights_on_until_overwhelming_sun_or_expiry(self) -> None:
        """Moderate brightening during dwell stays ON; sustained 450 lx sun overrides."""
        engine = DaylightEngine(
            DaylightConfig(
                dark_threshold_lux=60,
                bright_threshold_lux=180,
                min_on_dwell_seconds=600,
                bright_stable_seconds=90,
            )
        )
        t = 0.0
        engine.update_environment(
            now=t, raw_lux=40.0, sun_elevation=20.0, cloud_coverage=80.0, weather_condition="cloudy"
        )
        engine.set_lights_state(lights_on=True, brightness_fraction=0.8, now=t)

        # Moderate brightening to 230 lx for 4 minutes (inside 10-min dwell) -> stays ON!
        for _ in range(8):
            t += 30.0
            snap = engine.update_environment(
                now=t, raw_lux=230.0, sun_elevation=22.0, cloud_coverage=20.0, weather_condition="sunny"
            )
        self.assertFalse(snap.sufficient)

        # Now full blazing sunshine hits 500 lx sustained for 2 minutes -> cleanly suppresses!
        for _ in range(8):
            t += 20.0
            snap = engine.update_environment(
                now=t, raw_lux=520.0, sun_elevation=25.0, cloud_coverage=5.0, weather_condition="sunny"
            )
        self.assertTrue(snap.sufficient)

    def test_brief_shadow_does_not_turn_lights_on_in_bright_day(self) -> None:
        """Walking past a lux sensor for 15s should not trigger lights on a sunny day."""
        engine = DaylightEngine(
            DaylightConfig(dark_threshold_lux=60, bright_threshold_lux=180, dark_stable_seconds=35)
        )
        t = 0.0
        snap = engine.update_environment(
            now=t, raw_lux=320.0, sun_elevation=30.0, cloud_coverage=10.0, weather_condition="sunny"
        )
        self.assertTrue(snap.sufficient)

        # 15-second shadow drops sensor to 20 lx, then recovers
        t += 15.0
        snap = engine.update_environment(
            now=t, raw_lux=20.0, sun_elevation=30.0, cloud_coverage=10.0, weather_condition="sunny"
        )
        self.assertTrue(snap.sufficient)

        t += 15.0
        snap = engine.update_environment(
            now=t, raw_lux=310.0, sun_elevation=30.0, cloud_coverage=10.0, weather_condition="sunny"
        )
        self.assertTrue(snap.sufficient)

    def test_no_lux_sensor_fallback_mode(self) -> None:
        """Rooms without an illuminance sensor still work smoothly via solar * weather."""
        engine = DaylightEngine(
            DaylightConfig(min_on_dwell_seconds=0, bright_stable_seconds=60, dark_stable_seconds=30)
        )
        t = 0.0
        # Bright midday clear sky -> sufficient
        snap = engine.update_environment(
            now=t, raw_lux=None, sun_elevation=30.0, cloud_coverage=10.0, weather_condition="sunny"
        )
        self.assertTrue(snap.sufficient)
        self.assertIsNone(snap.raw_lux)

        # Sun sets below horizon -> dark after stability hold
        for _ in range(4):
            t += 20.0
            snap = engine.update_environment(
                now=t, raw_lux=None, sun_elevation=-5.0, cloud_coverage=10.0, weather_condition="clear-night"
            )
        self.assertFalse(snap.sufficient)

    def test_daylight_harvesting_scales_smoothly(self) -> None:
        engine = DaylightEngine(
            DaylightConfig(dark_threshold_lux=60, bright_threshold_lux=180, daylight_harvesting=True)
        )
        dark_snap = engine.update_environment(
            now=0.0, raw_lux=10.0, sun_elevation=10.0, force_immediate=True
        )
        mid_snap = engine.update_environment(
            now=10.0, raw_lux=100.0, sun_elevation=15.0, force_immediate=True
        )
        bright_snap = engine.update_environment(
            now=20.0, raw_lux=220.0, sun_elevation=25.0, force_immediate=True
        )
        self.assertEqual(dark_snap.harvesting_scale, 1.0)
        self.assertLess(mid_snap.harvesting_scale, 1.0)
        self.assertGreater(mid_snap.harvesting_scale, 0.35)
        self.assertAlmostEqual(bright_snap.harvesting_scale, 0.35, places=2)


if __name__ == "__main__":
    unittest.main()
