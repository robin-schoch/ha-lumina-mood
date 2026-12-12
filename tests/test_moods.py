"""Tests for circadian and static mood profiles."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

COMP_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "lumina_mood"


def _load_moods():
    pkg_name = "lumina_mood_pure"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(COMP_DIR)]
        sys.modules[pkg_name] = pkg

    for name in ("const", "moods"):
        full = f"{pkg_name}.{name}"
        if full not in sys.modules:
            spec = importlib.util.spec_from_file_location(full, COMP_DIR / f"{name}.py")
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            sys.modules[full] = mod
            spec.loader.exec_module(mod)
    return sys.modules[f"{pkg_name}.const"], sys.modules[f"{pkg_name}.moods"]


const_mod, moods_mod = _load_moods()


class TestMoodsAndCircadian(unittest.TestCase):
    """Verify distinct static moods and smooth circadian progression."""

    def test_all_static_moods_are_distinct(self) -> None:
        signatures = set()
        for mood_name, profile in moods_mod.STATIC_MOODS.items():
            sig = (
                profile.primary.brightness_pct if profile.primary else None,
                profile.primary.color_temp_kelvin if profile.primary else None,
                profile.secondary.brightness_pct if profile.secondary else None,
                profile.accent.brightness_pct if profile.accent else None,
                profile.primary.rgb_color if profile.primary else None,
            )
            self.assertNotIn(sig, signatures, f"Duplicate mood profile detected for {mood_name}")
            signatures.add(sig)

    def test_movie_mood_turns_primary_off(self) -> None:
        movie = moods_mod.resolve_mood_profile(
            const_mod.MOOD_MOVIE, sun_elevation=-5.0, local_hour=21.0
        )
        self.assertIsNotNone(movie.primary)
        self.assertTrue(movie.primary.is_off)
        self.assertFalse(movie.allow_daylight_suppression)

    def test_circadian_auto_shifts_warm_to_cool_to_nightlight(self) -> None:
        midday = moods_mod.compute_circadian_profile(sun_elevation=45.0, local_hour=13.0)
        golden = moods_mod.compute_circadian_profile(sun_elevation=6.0, local_hour=18.5)
        evening = moods_mod.compute_circadian_profile(sun_elevation=-8.0, local_hour=21.5)
        midnight = moods_mod.compute_circadian_profile(sun_elevation=-25.0, local_hour=2.0)

        self.assertGreater(midday.primary.color_temp_kelvin, golden.primary.color_temp_kelvin)
        self.assertGreater(golden.primary.color_temp_kelvin, evening.primary.color_temp_kelvin)
        self.assertGreater(evening.primary.color_temp_kelvin, midnight.primary.color_temp_kelvin)
        self.assertLessEqual(midnight.primary.brightness_pct, 25)
        self.assertGreaterEqual(midday.primary.brightness_pct, 90)

    def test_cooldown_dims_all_active_roles(self) -> None:
        day = moods_mod.STATIC_MOODS[const_mod.MOOD_DAY]
        cool = day.for_cooldown()
        self.assertLess(cool.primary.brightness_pct, day.primary.brightness_pct)
        self.assertLess(cool.secondary.brightness_pct, day.secondary.brightness_pct)
        self.assertLess(cool.accent.brightness_pct, day.accent.brightness_pct)

    def test_kelvin_to_rgb_bounds(self) -> None:
        for k in (1800, 2200, 2700, 3500, 4500, 6500):
            r, g, b = moods_mod.kelvin_to_rgb(k)
            for ch in (r, g, b):
                self.assertGreaterEqual(ch, 0)
                self.assertLessEqual(ch, 255)


if __name__ == "__main__":
    unittest.main()
