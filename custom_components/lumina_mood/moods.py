"""Circadian curve and mood lighting profiles for Lumina Mood.

Pure Python module with zero Home Assistant runtime dependency so it can be
tested deterministically in isolation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .const import (
    DAY_GRADIENTS,
    DINNER_GRADIENTS,
    GRADIENT_ALL,
    MOOD_AUTO,
    MOOD_CLEAN,
    MOOD_COOK,
    MOOD_DAY,
    MOOD_DINNER,
    MOOD_FOCUS,
    MOOD_MOVIE,
    MOOD_NIGHT,
    MOOD_PARTY,
    MOOD_RELAX,
    MOVIE_GRADIENTS,
    NIGHT_GRADIENTS,
    PARTY_GRADIENTS,
    RELAX_GRADIENTS,
)


@dataclass(frozen=True)
class LightTarget:
    """Desired lighting state for a light role (primary, secondary, or accent)."""

    brightness_pct: int  # 0..100 (0 means turn off)
    color_temp_kelvin: int | None = None
    rgb_color: tuple[int, int, int] | None = None
    transition: float = 2.5
    gradient_palette: tuple[str, ...] = ()

    @property
    def is_off(self) -> bool:
        """Return True if this target turns the light group off."""
        return self.brightness_pct <= 0

    @property
    def brightness_255(self) -> int:
        """Return brightness scaled to Home Assistant's 0..255 range."""
        clamped = max(0, min(100, self.brightness_pct))
        return round(clamped * 255 / 100)

    def scaled(
        self,
        factor: float,
        *,
        min_pct: int = 8,
        transition: float | None = None,
    ) -> LightTarget:
        """Return a copy with brightness scaled by factor (for cooldown or harvesting)."""
        if self.is_off:
            return self
        scaled_pct = max(min_pct, min(100, round(self.brightness_pct * factor)))
        return LightTarget(
            brightness_pct=scaled_pct,
            color_temp_kelvin=self.color_temp_kelvin,
            rgb_color=self.rgb_color,
            transition=self.transition if transition is None else transition,
            gradient_palette=self.gradient_palette,
        )


@dataclass(frozen=True)
class MoodProfile:
    """Resolved lighting targets for primary, secondary, and accent light roles."""

    name: str
    primary: LightTarget | None
    secondary: LightTarget | None
    accent: LightTarget | None
    cooldown_scale: float = 0.55
    allow_daylight_suppression: bool = True

    def for_cooldown(self) -> MoodProfile:
        """Return dimmed variant for occupancy cooldown warning."""
        return MoodProfile(
            name=self.name,
            primary=(
                None
                if self.primary is None
                else self.primary.scaled(self.cooldown_scale, min_pct=10, transition=3.0)
            ),
            secondary=(
                None
                if self.secondary is None
                else self.secondary.scaled(
                    self.cooldown_scale, min_pct=8, transition=3.0
                )
            ),
            accent=(
                None
                if self.accent is None
                else self.accent.scaled(self.cooldown_scale, min_pct=10, transition=3.0)
            ),
            cooldown_scale=self.cooldown_scale,
            allow_daylight_suppression=self.allow_daylight_suppression,
        )

    def with_harvesting(self, scale: float, transition: float = 6.0) -> MoodProfile:
        """Return smoothly dimmed variant for daylight harvesting."""
        clamped = max(0.2, min(1.0, scale))
        if clamped >= 0.99:
            return self
        return MoodProfile(
            name=self.name,
            primary=(
                None
                if self.primary is None
                else self.primary.scaled(clamped, min_pct=15, transition=transition)
            ),
            secondary=(
                None
                if self.secondary is None
                else self.secondary.scaled(
                    min(1.0, clamped * 1.05), min_pct=12, transition=transition
                )
            ),
            accent=(
                None
                if self.accent is None
                else self.accent.scaled(
                    min(1.0, clamped * 1.1), min_pct=15, transition=transition
                )
            ),
            cooldown_scale=self.cooldown_scale,
            allow_daylight_suppression=self.allow_daylight_suppression,
        )

    def mean_brightness_fraction(self) -> float:
        """Return average brightness fraction (0..1) across active roles."""
        active = [
            target.brightness_pct / 100.0
            for target in (self.primary, self.secondary, self.accent)
            if target is not None and not target.is_off
        ]
        if not active:
            return 0.0
        return sum(active) / len(active)


def kelvin_to_rgb(kelvin: int) -> tuple[int, int, int]:
    """Convert color temperature in Kelvin (1500..6500) to approximate sRGB."""
    temp = max(1500, min(6500, kelvin)) / 100.0

    if temp <= 66.0:
        red = 255.0
        green = 99.4708025861 * math.log(temp) - 161.1195681661
        if temp <= 19.0:
            blue = 0.0
        else:
            blue = 138.5177312231 * math.log(temp - 10.0) - 305.0447927307
    else:
        red = 329.698727446 * ((temp - 60.0) ** -0.1332047592)
        green = 288.1221695283 * ((temp - 60.0) ** -0.0755148492)
        blue = 255.0

    return (
        int(max(0, min(255, round(red)))),
        int(max(0, min(255, round(green)))),
        int(max(0, min(255, round(blue)))),
    )


STATIC_MOODS: dict[str, MoodProfile] = {
    MOOD_DAY: MoodProfile(
        name=MOOD_DAY,
        primary=LightTarget(
            brightness_pct=92,
            color_temp_kelvin=3600,
            rgb_color=kelvin_to_rgb(3600),
            transition=2.5,
        ),
        secondary=LightTarget(
            brightness_pct=65,
            color_temp_kelvin=3200,
            rgb_color=kelvin_to_rgb(3200),
            transition=2.5,
        ),
        accent=LightTarget(
            brightness_pct=85,
            color_temp_kelvin=3200,
            rgb_color=kelvin_to_rgb(3200),
            transition=2.5,
            gradient_palette=tuple(DAY_GRADIENTS),
        ),
        cooldown_scale=0.6,
        allow_daylight_suppression=True,
    ),
    MOOD_FOCUS: MoodProfile(
        name=MOOD_FOCUS,
        primary=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=4200,
            rgb_color=kelvin_to_rgb(4200),
            transition=2.0,
        ),
        secondary=LightTarget(
            brightness_pct=80,
            color_temp_kelvin=4000,
            rgb_color=kelvin_to_rgb(4000),
            transition=2.0,
        ),
        accent=LightTarget(
            brightness_pct=60,
            color_temp_kelvin=4000,
            rgb_color=kelvin_to_rgb(4000),
            transition=2.0,
            gradient_palette=tuple(DAY_GRADIENTS),
        ),
        cooldown_scale=0.65,
        allow_daylight_suppression=True,
    ),
    MOOD_RELAX: MoodProfile(
        name=MOOD_RELAX,
        primary=LightTarget(
            brightness_pct=60,
            color_temp_kelvin=2450,
            rgb_color=kelvin_to_rgb(2450),
            transition=3.0,
        ),
        secondary=LightTarget(
            brightness_pct=70,
            color_temp_kelvin=2300,
            rgb_color=kelvin_to_rgb(2300),
            transition=3.0,
        ),
        accent=LightTarget(
            brightness_pct=75,
            color_temp_kelvin=2300,
            rgb_color=kelvin_to_rgb(2300),
            transition=3.0,
            gradient_palette=tuple(RELAX_GRADIENTS),
        ),
        cooldown_scale=0.5,
        allow_daylight_suppression=True,
    ),
    MOOD_NIGHT: MoodProfile(
        name=MOOD_NIGHT,
        primary=LightTarget(
            brightness_pct=22,
            color_temp_kelvin=2100,
            rgb_color=kelvin_to_rgb(2100),
            transition=3.0,
        ),
        secondary=LightTarget(
            brightness_pct=35,
            color_temp_kelvin=2050,
            rgb_color=kelvin_to_rgb(2050),
            transition=3.0,
        ),
        accent=LightTarget(
            brightness_pct=40,
            color_temp_kelvin=2050,
            rgb_color=kelvin_to_rgb(2050),
            transition=3.0,
            gradient_palette=tuple(NIGHT_GRADIENTS),
        ),
        cooldown_scale=0.45,
        allow_daylight_suppression=False,
    ),
    MOOD_MOVIE: MoodProfile(
        name=MOOD_MOVIE,
        primary=LightTarget(brightness_pct=0, transition=3.5),
        secondary=LightTarget(
            brightness_pct=18,
            color_temp_kelvin=2200,
            rgb_color=(255, 145, 72),
            transition=3.5,
        ),
        accent=LightTarget(
            brightness_pct=35,
            color_temp_kelvin=2200,
            rgb_color=(120, 140, 255),
            transition=3.5,
            gradient_palette=tuple(MOVIE_GRADIENTS),
        ),
        cooldown_scale=0.5,
        allow_daylight_suppression=False,
    ),
    MOOD_DINNER: MoodProfile(
        name=MOOD_DINNER,
        primary=LightTarget(
            brightness_pct=68,
            color_temp_kelvin=2650,
            rgb_color=kelvin_to_rgb(2650),
            transition=2.8,
        ),
        secondary=LightTarget(
            brightness_pct=55,
            color_temp_kelvin=2400,
            rgb_color=kelvin_to_rgb(2400),
            transition=2.8,
        ),
        accent=LightTarget(
            brightness_pct=70,
            color_temp_kelvin=2400,
            rgb_color=kelvin_to_rgb(2400),
            transition=2.8,
            gradient_palette=tuple(DINNER_GRADIENTS),
        ),
        cooldown_scale=0.55,
        allow_daylight_suppression=False,
    ),
    MOOD_COOK: MoodProfile(
        name=MOOD_COOK,
        primary=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=3900,
            rgb_color=kelvin_to_rgb(3900),
            transition=1.8,
        ),
        secondary=LightTarget(
            brightness_pct=90,
            color_temp_kelvin=3700,
            rgb_color=kelvin_to_rgb(3700),
            transition=1.8,
        ),
        accent=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=3800,
            rgb_color=kelvin_to_rgb(3800),
            transition=1.8,
        ),
        cooldown_scale=0.65,
        allow_daylight_suppression=False,
    ),
    MOOD_CLEAN: MoodProfile(
        name=MOOD_CLEAN,
        primary=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=4500,
            rgb_color=kelvin_to_rgb(4500),
            transition=1.2,
        ),
        secondary=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=4500,
            rgb_color=kelvin_to_rgb(4500),
            transition=1.2,
        ),
        accent=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=4500,
            rgb_color=kelvin_to_rgb(4500),
            transition=1.2,
        ),
        cooldown_scale=0.75,
        allow_daylight_suppression=False,
    ),
    MOOD_PARTY: MoodProfile(
        name=MOOD_PARTY,
        primary=LightTarget(
            brightness_pct=75,
            color_temp_kelvin=2900,
            rgb_color=(255, 105, 180),
            transition=1.5,
        ),
        secondary=LightTarget(
            brightness_pct=90,
            color_temp_kelvin=2700,
            rgb_color=(110, 80, 255),
            transition=1.5,
        ),
        accent=LightTarget(
            brightness_pct=100,
            color_temp_kelvin=2700,
            rgb_color=(0, 220, 255),
            transition=1.5,
            gradient_palette=tuple(PARTY_GRADIENTS),
        ),
        cooldown_scale=0.65,
        allow_daylight_suppression=False,
    ),
}


def compute_circadian_profile(
    sun_elevation: float | None,
    local_hour: float,
) -> MoodProfile:
    """Compute a smooth continuous circadian lighting profile for `auto` mood.

    Uses solar elevation when available, gracefully blended with late-night
    sleep hours (23:00 - 05:30) so midnight trips never blast bright light.
    """
    # Late-night quiet hours: gentle warm nightlight
    if local_hour >= 23.0 or local_hour < 5.5:
        if local_hour >= 23.0:
            # Smoothly fade from evening into nightlight between 23:00 and 23:45
            t = min(1.0, (local_hour - 23.0) / 0.75)
        elif local_hour >= 4.75:
            # Smoothly wake up between 04:45 and 05:30
            t = max(0.0, (5.5 - local_hour) / 0.75)
        else:
            t = 1.0

        kelvin = round(2400 - 300 * t)
        primary_pct = round(55 - 35 * t)
        secondary_pct = round(65 - 32 * t)
        accent_pct = round(68 - 30 * t)
        return MoodProfile(
            name="auto_night",
            primary=LightTarget(
                brightness_pct=primary_pct,
                color_temp_kelvin=kelvin,
                rgb_color=kelvin_to_rgb(kelvin),
                transition=3.0,
            ),
            secondary=LightTarget(
                brightness_pct=secondary_pct,
                color_temp_kelvin=max(2000, kelvin - 100),
                rgb_color=kelvin_to_rgb(max(2000, kelvin - 100)),
                transition=3.0,
            ),
            accent=LightTarget(
                brightness_pct=accent_pct,
                color_temp_kelvin=max(2000, kelvin - 100),
                rgb_color=kelvin_to_rgb(max(2000, kelvin - 100)),
                transition=3.0,
                gradient_palette=tuple(NIGHT_GRADIENTS),
            ),
            cooldown_scale=0.5,
            allow_daylight_suppression=True,
        )

    # Solar daylight progression: smooth curve from -6 deg (0.0) to +35 deg (1.0)
    if sun_elevation is not None:
        raw_phase = (sun_elevation + 6.0) / 41.0
        solar_phase = max(0.0, min(1.0, raw_phase))
        # Smoothstep for natural transitions near sunrise/sunset
        solar_phase = solar_phase * solar_phase * (3.0 - 2.0 * solar_phase)
    else:
        # Fallback circadian cosine peaking at 13:00
        solar_phase = max(0.0, math.cos((local_hour - 13.0) * math.pi / 12.0))

    # Evening wind-down after 20:00 even during high-latitude summer sunsets
    if local_hour >= 20.0:
        evening_cap = max(0.0, 1.0 - (local_hour - 20.0) / 3.0)
        solar_phase = min(solar_phase, evening_cap)

    kelvin = round(2350 + 1650 * solar_phase)  # 2350K warm evening -> 4000K crisp day
    secondary_kelvin = max(2200, kelvin - 200)
    primary_pct = round(58 + 37 * solar_phase)  # 58%..95%
    secondary_pct = round(68 + 7 * solar_phase)  # 68%..75%
    accent_pct = round(72 + 16 * solar_phase)  # 72%..88%

    if solar_phase >= 0.55:
        palette = tuple(DAY_GRADIENTS)
        phase_name = "auto_day"
    elif solar_phase >= 0.15:
        palette = tuple(RELAX_GRADIENTS)
        phase_name = "auto_golden"
    else:
        palette = tuple(RELAX_GRADIENTS if local_hour < 22.0 else NIGHT_GRADIENTS)
        phase_name = "auto_evening"

    return MoodProfile(
        name=phase_name,
        primary=LightTarget(
            brightness_pct=primary_pct,
            color_temp_kelvin=kelvin,
            rgb_color=kelvin_to_rgb(kelvin),
            transition=2.5,
        ),
        secondary=LightTarget(
            brightness_pct=secondary_pct,
            color_temp_kelvin=secondary_kelvin,
            rgb_color=kelvin_to_rgb(secondary_kelvin),
            transition=2.5,
        ),
        accent=LightTarget(
            brightness_pct=accent_pct,
            color_temp_kelvin=secondary_kelvin,
            rgb_color=kelvin_to_rgb(secondary_kelvin),
            transition=2.5,
            gradient_palette=palette or tuple(GRADIENT_ALL),
        ),
        cooldown_scale=0.55,
        allow_daylight_suppression=True,
    )


def resolve_mood_profile(
    mood: str,
    *,
    sun_elevation: float | None,
    local_hour: float,
) -> MoodProfile:
    """Resolve a mood name to a concrete MoodProfile."""
    if mood == MOOD_AUTO:
        return compute_circadian_profile(sun_elevation, local_hour)
    return STATIC_MOODS.get(mood, STATIC_MOODS[MOOD_DAY])


EMERGENCY_PROFILE = MoodProfile(
    name="emergency",
    primary=LightTarget(
        brightness_pct=100,
        color_temp_kelvin=5000,
        rgb_color=(255, 255, 255),
        transition=0.5,
    ),
    secondary=LightTarget(
        brightness_pct=100,
        color_temp_kelvin=5000,
        rgb_color=(255, 255, 255),
        transition=0.5,
    ),
    accent=LightTarget(
        brightness_pct=100,
        color_temp_kelvin=5000,
        rgb_color=(255, 255, 255),
        transition=0.5,
    ),
    cooldown_scale=1.0,
    allow_daylight_suppression=False,
)
