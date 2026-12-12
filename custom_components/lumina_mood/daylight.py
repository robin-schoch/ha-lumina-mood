"""Weather-immune Daylight & Self-Illumination Engine for Lumina Mood.

Pure Python module with zero Home Assistant runtime dependency.

Solves all five causes of weather-induced light flickering:
1. Self-illumination feedback loop: automatically learns the indoor lux
   contribution of the room's artificial lights and subtracts it to estimate
   true natural ambient lux.
2. Weather entity jitter: continuously fuses solar elevation + low-pass filtered
   cloud attenuation (10 min time constant) with NO cliff-edge step jumps and
   NO immediate overrides on weather updates.
3. Passing clouds & brief shadows: asymmetric EMA filtering + weather-aware
   adaptive hysteresis band widening + sustained stability timers.
4. Short-cycling during changeable weather: minimum on-dwell lockout while a
   room is occupied (only overridden by sustained overwhelming bright sun).
5. Harsh binary switching: continuous daylight harvesting scale (0.25..1.0)
   for smooth brightness blending across overcast twilight periods.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from .const import (
    DEFAULT_BRIGHT_STABLE_SECONDS,
    DEFAULT_BRIGHT_THRESHOLD_LUX,
    DEFAULT_DARK_STABLE_SECONDS,
    DEFAULT_DARK_THRESHOLD_LUX,
    DEFAULT_MIN_ON_DWELL_MINUTES,
)

# Weather condition fallback transmission factors when cloud_coverage is absent
WEATHER_CONDITION_TRANSMISSION: dict[str, float] = {
    "sunny": 1.00,
    "clear-night": 0.00,
    "partlycloudy": 0.78,
    "windy": 0.85,
    "windy-variant": 0.72,
    "cloudy": 0.48,
    "fog": 0.38,
    "hail": 0.30,
    "rainy": 0.34,
    "snowy": 0.42,
    "snowy-rainy": 0.32,
    "pouring": 0.22,
    "lightning": 0.25,
    "lightning-rainy": 0.20,
    "exceptional": 0.40,
}

VARIABLE_WEATHER_CONDITIONS: frozenset[str] = frozenset(
    {
        "partlycloudy",
        "cloudy",
        "windy-variant",
        "rainy",
        "snowy-rainy",
        "pouring",
        "lightning",
        "lightning-rainy",
    }
)


@dataclass(frozen=True)
class DaylightConfig:
    """User-tunable daylight parameters (all have zero-click defaults)."""

    dark_threshold_lux: float = DEFAULT_DARK_THRESHOLD_LUX
    bright_threshold_lux: float = DEFAULT_BRIGHT_THRESHOLD_LUX
    min_on_dwell_seconds: float = DEFAULT_MIN_ON_DWELL_MINUTES * 60.0
    bright_stable_seconds: float = float(DEFAULT_BRIGHT_STABLE_SECONDS)
    dark_stable_seconds: float = float(DEFAULT_DARK_STABLE_SECONDS)
    daylight_harvesting: bool = True


@dataclass(frozen=True)
class DaylightSnapshot:
    """Complete immutable daylight evaluation output for controller & diagnostics."""

    sufficient: bool
    reason: str
    daylight_factor: float  # 0.0 .. 1.0 (0%..100%)
    harvesting_scale: float  # 0.25 .. 1.0 brightness multiplier when lights are on
    raw_lux: float | None
    natural_lux: float | None
    smoothed_natural_lux: float | None
    estimated_light_lux: float
    active_dark_threshold: float
    active_bright_threshold: float
    solar_factor: float
    weather_factor: float
    variability: float
    pending_target: bool | None
    pending_remaining_s: float
    dwell_remaining_s: float


def compute_solar_factor(elevation: float | None) -> float:
    """Return smooth daylight solar factor in [0.0, 1.0] from sun elevation.

    -6 deg (civil twilight) -> 0.0, +25 deg -> 1.0, smooth cubic curve (no cliffs).
    """
    if elevation is None:
        return 0.5
    if elevation <= -6.0:
        return 0.0
    if elevation >= 25.0:
        return 1.0
    t = (elevation + 6.0) / 31.0
    return t * t * (3.0 - 2.0 * t)


def compute_raw_weather_factor(
    cloud_coverage: float | None,
    weather_condition: str | None,
) -> float:
    """Return instantaneous sky transmission factor in [0.22, 1.0]."""
    if cloud_coverage is not None:
        clamped = max(0.0, min(100.0, cloud_coverage))
        # Smooth attenuation: 0% clouds -> 1.0, 100% overcast -> 0.35
        return 1.0 - 0.65 * ((clamped / 100.0) ** 1.15)
    if weather_condition:
        return WEATHER_CONDITION_TRANSMISSION.get(weather_condition.lower(), 0.75)
    return 0.85


class DaylightEngine:
    """Stateful, weather-immune daylight evaluator for one room."""

    # EMA time constants (seconds)
    LUX_TAU_UP_SECONDS = 45.0
    LUX_TAU_DOWN_SECONDS = 25.0
    WEATHER_TAU_SECONDS = 600.0  # 10 min low-pass filter on weather jitter
    VARIABILITY_WINDOW_SECONDS = 900.0  # 15 min rolling window

    # Artificial light calibration constants
    CALIBRATION_EMA_ALPHA = 0.30
    MAX_REASONABLE_LIGHT_LUX = 600.0

    def __init__(
        self,
        config: DaylightConfig | None = None,
        *,
        initial_estimated_light_lux: float = 0.0,
    ) -> None:
        """Initialize the daylight engine."""
        self.config = config or DaylightConfig()
        self._estimated_light_lux: float = max(
            0.0, min(self.MAX_REASONABLE_LIGHT_LUX, initial_estimated_light_lux)
        )
        self._calibration_samples: int = 1 if initial_estimated_light_lux > 0 else 0

        # Filtered state
        self._raw_lux: float | None = None
        self._smoothed_natural_lux: float | None = None
        self._last_lux_ts: float | None = None
        self._smoothed_weather_factor: float = 0.85
        self._last_weather_ts: float | None = None
        self._sun_elevation: float | None = None
        self._weather_condition: str | None = None
        self._cloud_coverage: float | None = None

        # Rolling natural lux samples (timestamp, natural_lux) for variability
        self._lux_history: deque[tuple[float, float]] = deque()

        # Schmitt trigger & stability state
        self._sufficient: bool = False
        self._initialized: bool = False
        self._pending_target: bool | None = None
        self._pending_since_ts: float | None = None
        self._pending_required_s: float = 0.0

        # Minimum on-dwell state
        self._lights_on_since_ts: float | None = None
        self._active_brightness_fraction: float = 0.0

        self._last_snapshot = DaylightSnapshot(
            sufficient=False,
            reason="initializing",
            daylight_factor=0.0,
            harvesting_scale=1.0,
            raw_lux=None,
            natural_lux=None,
            smoothed_natural_lux=None,
            estimated_light_lux=self._estimated_light_lux,
            active_dark_threshold=self.config.dark_threshold_lux,
            active_bright_threshold=self.config.bright_threshold_lux,
            solar_factor=0.0,
            weather_factor=self._smoothed_weather_factor,
            variability=0.0,
            pending_target=None,
            pending_remaining_s=0.0,
            dwell_remaining_s=0.0,
        )

    @property
    def estimated_light_lux(self) -> float:
        """Return learned full-brightness indoor artificial lux contribution."""
        return self._estimated_light_lux

    @property
    def calibration_samples(self) -> int:
        """Return number of self-illumination calibration samples recorded."""
        return self._calibration_samples

    @property
    def snapshot(self) -> DaylightSnapshot:
        """Return the latest daylight snapshot."""
        return self._last_snapshot

    def update_config(self, config: DaylightConfig) -> None:
        """Update tunable configuration."""
        self.config = config

    def reset_calibration(self) -> None:
        """Reset learned artificial light contribution."""
        self._estimated_light_lux = 0.0
        self._calibration_samples = 0

    def set_lights_state(
        self,
        *,
        lights_on: bool,
        brightness_fraction: float,
        now: float,
    ) -> None:
        """Inform the engine of current artificial light output and on-dwell timing."""
        clamped_brightness = max(0.0, min(1.0, brightness_fraction)) if lights_on else 0.0
        if lights_on and self._lights_on_since_ts is None:
            self._lights_on_since_ts = now
        elif not lights_on:
            self._lights_on_since_ts = None
        self._active_brightness_fraction = clamped_brightness

    def record_light_transition_calibration(
        self,
        *,
        lux_before: float,
        lux_after: float,
        brightness_before: float,
        brightness_after: float,
    ) -> float | None:
        """Learn artificial lux contribution from a controlled light transition.

        Returns the updated estimated_full_light_lux if a valid sample was
        incorporated, else None.
        """
        delta_b = brightness_after - brightness_before
        if abs(delta_b) < 0.25:
            return None

        delta_lux = lux_after - lux_before
        # A valid transition must have lux move in the same direction as brightness
        if delta_b > 0 and delta_lux < 0:
            return None
        if delta_b < 0 and delta_lux > 0:
            return None

        implied_full = abs(delta_lux) / abs(delta_b)
        if implied_full > self.MAX_REASONABLE_LIGHT_LUX:
            return None

        if self._calibration_samples == 0:
            self._estimated_light_lux = implied_full
        else:
            alpha = self.CALIBRATION_EMA_ALPHA
            self._estimated_light_lux = (
                (1.0 - alpha) * self._estimated_light_lux + alpha * implied_full
            )
        self._calibration_samples += 1
        return self._estimated_light_lux

    def update_environment(
        self,
        *,
        now: float,
        raw_lux: float | None = None,
        sun_elevation: float | None = None,
        cloud_coverage: float | None = None,
        weather_condition: str | None = None,
        force_immediate: bool = False,
    ) -> DaylightSnapshot:
        """Ingest new sensor/sun/weather inputs and compute a stable decision.

        Note: `force_immediate=True` should ONLY be used during initial startup
        or explicit user threshold edits—NEVER on weather updates!
        """
        if sun_elevation is not None:
            self._sun_elevation = sun_elevation
        if cloud_coverage is not None:
            self._cloud_coverage = cloud_coverage
        if weather_condition is not None:
            self._weather_condition = weather_condition

        # 1. Update heavily low-pass filtered weather factor
        raw_weather = compute_raw_weather_factor(
            self._cloud_coverage, self._weather_condition
        )
        if self._last_weather_ts is None or force_immediate:
            self._smoothed_weather_factor = raw_weather
        else:
            dt_w = max(0.0, now - self._last_weather_ts)
            if dt_w > 0:
                alpha_w = 1.0 - math.exp(-dt_w / self.WEATHER_TAU_SECONDS)
                self._smoothed_weather_factor += alpha_w * (
                    raw_weather - self._smoothed_weather_factor
                )
        self._last_weather_ts = now

        solar = compute_solar_factor(self._sun_elevation)
        prior_factor = max(0.0, min(1.0, solar * self._smoothed_weather_factor))

        # 2. Compute natural ambient lux (subtracting learned self-illumination!)
        natural_lux: float | None = None
        if raw_lux is not None:
            self._raw_lux = max(0.0, raw_lux)
        if self._raw_lux is not None:
            artificial_contrib = (
                self._estimated_light_lux * self._active_brightness_fraction
            )
            natural_lux = max(0.0, self._raw_lux - artificial_contrib)

            if self._smoothed_natural_lux is None or force_immediate:
                self._smoothed_natural_lux = natural_lux
            else:
                dt_l = max(0.0, now - (self._last_lux_ts or now))
                if dt_l > 0:
                    tau = (
                        self.LUX_TAU_UP_SECONDS
                        if natural_lux >= self._smoothed_natural_lux
                        else self.LUX_TAU_DOWN_SECONDS
                    )
                    alpha_l = 1.0 - math.exp(-dt_l / tau)
                    self._smoothed_natural_lux += alpha_l * (
                        natural_lux - self._smoothed_natural_lux
                    )
            self._last_lux_ts = now

            # Maintain rolling history for weather-variability estimation
            self._lux_history.append((now, natural_lux))
            cutoff = now - self.VARIABILITY_WINDOW_SECONDS
            while self._lux_history and self._lux_history[0][0] < cutoff:
                self._lux_history.popleft()

        variability = self._compute_variability()

        # 3. Compute adaptive thresholds (wide hysteresis, widened further in variable weather)
        dark_th = max(0.0, self.config.dark_threshold_lux)
        base_bright_th = max(dark_th + 30.0, self.config.bright_threshold_lux)
        # In variable weather, require more natural light before turning lights OFF
        bright_th = base_bright_th * (1.0 + 0.35 * variability)

        # 4. Evaluate desired daylight sufficiency
        desired, reason, daylight_factor = self._evaluate_desired(
            solar=solar,
            prior_factor=prior_factor,
            dark_th=dark_th,
            bright_th=bright_th,
        )

        # 5. Initial bootstrap snaps immediately so startup state is accurate
        if not self._initialized or force_immediate:
            self._sufficient = desired
            self._initialized = True
            self._clear_pending()
            dwell_remaining = self._dwell_remaining(now)
            harvesting = self._compute_harvesting_scale(dark_th, bright_th, prior_factor)
            self._last_snapshot = DaylightSnapshot(
                sufficient=self._sufficient,
                reason=reason,
                daylight_factor=daylight_factor,
                harvesting_scale=harvesting,
                raw_lux=self._raw_lux,
                natural_lux=natural_lux,
                smoothed_natural_lux=self._smoothed_natural_lux,
                estimated_light_lux=self._estimated_light_lux,
                active_dark_threshold=round(dark_th, 1),
                active_bright_threshold=round(bright_th, 1),
                solar_factor=round(solar, 3),
                weather_factor=round(self._smoothed_weather_factor, 3),
                variability=round(variability, 3),
                pending_target=None,
                pending_remaining_s=0.0,
                dwell_remaining_s=round(dwell_remaining, 1),
            )
            return self._last_snapshot

        # 6. Apply minimum on-dwell + stability timer before flipping state
        dwell_remaining = self._dwell_remaining(now)
        overwhelming_sun = self._is_overwhelming_sun(bright_th, solar)

        if desired == self._sufficient:
            self._clear_pending()
        else:
            # Guard: do NOT turn lights off for daylight while in minimum on-dwell
            # unless natural daylight is overwhelmingly bright.
            if desired is True and dwell_remaining > 0 and not overwhelming_sun:
                self._clear_pending()
                reason = "dwell_hold_active"
            else:
                required_s = self._required_stable_seconds(
                    target_sufficient=desired,
                    variability=variability,
                    overwhelming_sun=overwhelming_sun,
                )
                if self._pending_target != desired:
                    self._pending_target = desired
                    self._pending_since_ts = now
                    self._pending_required_s = required_s

                elapsed = max(0.0, now - (self._pending_since_ts or now))
                if elapsed >= self._pending_required_s:
                    self._sufficient = desired
                    self._clear_pending()
                else:
                    reason = (
                        "pending_daylight_suppress"
                        if desired
                        else "pending_daylight_dark"
                    )

        pending_remaining = 0.0
        if self._pending_target is not None and self._pending_since_ts is not None:
            pending_remaining = max(
                0.0, self._pending_required_s - (now - self._pending_since_ts)
            )

        harvesting = self._compute_harvesting_scale(dark_th, bright_th, prior_factor)

        self._last_snapshot = DaylightSnapshot(
            sufficient=self._sufficient,
            reason=reason,
            daylight_factor=daylight_factor,
            harvesting_scale=harvesting,
            raw_lux=self._raw_lux,
            natural_lux=None if natural_lux is None else round(natural_lux, 1),
            smoothed_natural_lux=(
                None
                if self._smoothed_natural_lux is None
                else round(self._smoothed_natural_lux, 1)
            ),
            estimated_light_lux=round(self._estimated_light_lux, 1),
            active_dark_threshold=round(dark_th, 1),
            active_bright_threshold=round(bright_th, 1),
            solar_factor=round(solar, 3),
            weather_factor=round(self._smoothed_weather_factor, 3),
            variability=round(variability, 3),
            pending_target=self._pending_target,
            pending_remaining_s=round(pending_remaining, 1),
            dwell_remaining_s=round(dwell_remaining, 1),
        )
        return self._last_snapshot

    def _evaluate_desired(
        self,
        *,
        solar: float,
        prior_factor: float,
        dark_th: float,
        bright_th: float,
    ) -> tuple[bool, str, float]:
        """Compute instantaneous desired daylight sufficiency without cliff jumps."""
        # If sun is clearly below civil twilight, natural daylight cannot be sufficient
        if self._sun_elevation is not None and self._sun_elevation <= -3.0:
            return False, "sun_below_horizon", 0.0

        # Sensor-backed mode (preferred)
        if self._smoothed_natural_lux is not None:
            lux = self._smoothed_natural_lux
            lux_factor = max(0.0, min(1.0, lux / max(bright_th, 1.0)))
            # Blend 80% measured natural lux + 20% smooth solar/weather prior for diagnostic score
            daylight_factor = round(0.80 * lux_factor + 0.20 * prior_factor, 3)

            if self._sufficient:
                # Currently daylight-sufficient -> only switch to dark below dark_th
                if lux < dark_th:
                    return False, "natural_lux_below_dark_threshold", daylight_factor
                return True, "natural_lux_maintaining_daylight", daylight_factor

            # Currently dark -> only suppress lights once lux rises above bright_th
            if lux >= bright_th and (self._sun_elevation is None or self._sun_elevation >= 2.0):
                return True, "natural_lux_above_bright_threshold", daylight_factor
            return False, "natural_lux_below_bright_threshold", daylight_factor

        # No-lux-sensor fallback mode: pure smooth solar * weather prior with wide hysteresis
        daylight_factor = round(prior_factor, 3)
        if self._sufficient:
            if prior_factor < 0.32:
                return False, "solar_weather_prior_dark", daylight_factor
            return True, "solar_weather_prior_daylight", daylight_factor

        if prior_factor >= 0.55:
            return True, "solar_weather_prior_bright", daylight_factor
        return False, "solar_weather_prior_below_bright", daylight_factor

    def _compute_variability(self) -> float:
        """Estimate weather/light variability in [0.0, 1.0] from lux spread & weather."""
        weather_var = 0.0
        if (
            self._weather_condition
            and self._weather_condition.lower() in VARIABLE_WEATHER_CONDITIONS
        ):
            weather_var = 0.45
        elif self._cloud_coverage is not None and 20.0 <= self._cloud_coverage <= 85.0:
            # Partly cloudy skies cause the worst cloud-shadow cycling
            weather_var = 0.50

        lux_var = 0.0
        if len(self._lux_history) >= 4:
            values = [v for _, v in self._lux_history]
            mean = sum(values) / len(values)
            if mean > 15.0:
                spread = max(values) - min(values)
                # Relative swing of 60%+ across 15 min -> high variability
                lux_var = max(0.0, min(1.0, (spread / max(mean, 30.0)) / 0.8))

        return max(weather_var, lux_var)

    def _required_stable_seconds(
        self,
        *,
        target_sufficient: bool,
        variability: float,
        overwhelming_sun: bool,
    ) -> float:
        """Compute stability hold time before applying a daylight state change."""
        if not target_sufficient:
            # Turning lights ON: stay responsive (default ~35s, slightly longer in variable clouds)
            return self.config.dark_stable_seconds * (1.0 + 0.35 * variability)

        if overwhelming_sun:
            return min(60.0, self.config.bright_stable_seconds)

        # Turning lights OFF for daylight: be patient, especially in variable weather!
        return self.config.bright_stable_seconds * (1.0 + 1.5 * variability)

    def _is_overwhelming_sun(self, bright_th: float, solar: float) -> bool:
        """Return True if natural light is unmistakably strong full daylight."""
        if self._smoothed_natural_lux is None:
            return solar >= 0.85 and self._smoothed_weather_factor >= 0.85
        # Compare against the base bright threshold (not variability-inflated) so
        # genuine storm-clearing sunshine (e.g. 40 -> 500 lx) isn't penalized for its own jump.
        overwhelming_th = max(self.config.bright_threshold_lux * 2.0, 350.0)
        return (
            self._smoothed_natural_lux >= overwhelming_th
            and (self._sun_elevation is None or self._sun_elevation >= 8.0)
        )

    def _dwell_remaining(self, now: float) -> float:
        """Return remaining minimum on-dwell seconds while artificial lights are on."""
        if self._lights_on_since_ts is None or self.config.min_on_dwell_seconds <= 0:
            return 0.0
        elapsed = max(0.0, now - self._lights_on_since_ts)
        return max(0.0, self.config.min_on_dwell_seconds - elapsed)

    def _compute_harvesting_scale(
        self,
        dark_th: float,
        bright_th: float,
        prior_factor: float,
    ) -> float:
        """Compute smooth brightness multiplier in [0.35, 1.0] for daylight harvesting."""
        if not self.config.daylight_harvesting:
            return 1.0

        if self._smoothed_natural_lux is not None:
            lux = self._smoothed_natural_lux
            low = dark_th * 0.4
            high = max(bright_th, low + 40.0)
            if lux <= low:
                return 1.0
            if lux >= high:
                return 0.35
            ratio = (lux - low) / (high - low)
            return round(1.0 - 0.65 * ratio, 3)

        # Fallback harvesting from prior factor
        if prior_factor <= 0.15:
            return 1.0
        if prior_factor >= 0.60:
            return 0.45
        ratio = (prior_factor - 0.15) / 0.45
        return round(1.0 - 0.55 * ratio, 3)

    def _clear_pending(self) -> None:
        self._pending_target = None
        self._pending_since_ts = None
        self._pending_required_s = 0.0
