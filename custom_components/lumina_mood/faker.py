"""Pure-Python presence simulation engine ("Faker Mode") for Lumina Mood.

Zero Home Assistant runtime dependency so scheduling, room movement, daylight
gating, and midnight trips can be tested deterministically with an injected RNG.
"""

from __future__ import annotations

import random
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from .const import (
    MOOD_AUTO,
    MOOD_COOK,
    MOOD_DAY,
    MOOD_DINNER,
    MOOD_FOCUS,
    MOOD_MOVIE,
    MOOD_NIGHT,
    MOOD_RELAX,
)

ROOM_ROLE_LIVING = "living"
ROOM_ROLE_KITCHEN = "kitchen"
ROOM_ROLE_BEDROOM = "bedroom"
ROOM_ROLE_BATHROOM = "bathroom"
ROOM_ROLE_OFFICE = "office"
ROOM_ROLE_HALLWAY = "hallway"
ROOM_ROLE_GENERAL = "general"
ROOM_ROLE_EXCLUDED = "excluded"

_EXCLUDED_KEYWORDS: tuple[str, ...] = (
    "server",
    "technik",
    "rack",
    "storage",
    "abstell",
    "keller",
    "basement",
    "garage",
    "void",
    "laundry",
    "waschk",
    "utility",
    "dachboden",
    "attic",
)
_KITCHEN_KEYWORDS: tuple[str, ...] = (
    "wohnk",
    "essz",
    "dining",
    "kuche",
    "küche",
    "kitchen",
)
_LIVING_KEYWORDS: tuple[str, ...] = (
    "wohnz",
    "living",
    "lounge",
    "sofa",
    "salon",
    "tv",
)
_BEDROOM_KEYWORDS: tuple[str, ...] = (
    "schlaf",
    "bedroom",
    "ankleide",
    "schrank",
    "closet",
    "wardrobe",
    "dressing",
    "master",
)
_BATHROOM_KEYWORDS: tuple[str, ...] = (
    "badez",
    "bad",
    "bath",
    "shower",
    "dusche",
    "wc",
    "toilet",
)
_OFFICE_KEYWORDS: tuple[str, ...] = (
    "office",
    "buro",
    "büro",
    "desk",
    "work",
    "study",
    "arbeits",
)
_HALLWAY_KEYWORDS: tuple[str, ...] = (
    "eingang",
    "flur",
    "gang",
    "hall",
    "entry",
    "corridor",
    "foyer",
    "vorraum",
)

_MIN_STEP_SECONDS = 60.0
_MAX_STEP_SECONDS = 2100.0
_DAYLIGHT_STANDBY_SECONDS = 300.0
_MAX_NON_HALLWAY_CONCURRENT = 2


def _matches_any(haystack: str, keywords: tuple[str, ...]) -> bool:
    for kw in keywords:
        if len(kw) <= 3:
            if re.search(rf"(?<![a-zäöüß]){re.escape(kw)}(?![a-zäöüß])", haystack):
                return True
        elif kw in haystack:
            return True
    return False


def classify_faker_room(
    name: str,
    area_ids: Iterable[str] = (),
) -> str:
    """Classify a room into a semantic Faker role from its name and HA area IDs."""
    tokens = [name, *area_ids]
    haystack = " ".join(str(part or "").lower().replace("_", " ").replace("-", " ") for part in tokens)

    if _matches_any(haystack, _EXCLUDED_KEYWORDS):
        return ROOM_ROLE_EXCLUDED
    if _matches_any(haystack, _KITCHEN_KEYWORDS):
        return ROOM_ROLE_KITCHEN
    if _matches_any(haystack, _LIVING_KEYWORDS):
        return ROOM_ROLE_LIVING
    if _matches_any(haystack, _BEDROOM_KEYWORDS):
        return ROOM_ROLE_BEDROOM
    if _matches_any(haystack, _BATHROOM_KEYWORDS):
        return ROOM_ROLE_BATHROOM
    if _matches_any(haystack, _OFFICE_KEYWORDS):
        return ROOM_ROLE_OFFICE
    if _matches_any(haystack, _HALLWAY_KEYWORDS):
        return ROOM_ROLE_HALLWAY
    return ROOM_ROLE_GENERAL


@dataclass(frozen=True)
class FakerRoomInfo:
    """Room descriptor passed to FakerEngine on each simulation step."""

    entry_id: str
    name: str
    role: str
    has_lights: bool = True
    daylight_sufficient: bool = False
    explicitly_excluded: bool = False


@dataclass(frozen=True)
class FakerDayPlan:
    """Daily jittered schedule so routines vary naturally day by day."""

    ordinal: int
    morning_start: float
    morning_end: float
    evening_start: float
    bedtime_start: float
    sleep_hour: float
    max_midnight_trips: int


@dataclass(frozen=True)
class FakerAction:
    """Output of one FakerEngine simulation step."""

    phase: str
    active_rooms: dict[str, str] = field(default_factory=dict)
    next_step_seconds: float = _DAYLIGHT_STANDBY_SECONDS
    summary: str = ""


@dataclass
class _ActiveVisit:
    """Tracked simulated occupancy inside a single room."""

    mood: str
    expires_ts: float
    is_anchor: bool = False


class FakerEngine:
    """Stateful, pure-Python presence simulation engine."""

    def __init__(self, rng: random.Random | None = None) -> None:
        """Initialize the simulation engine."""
        self._rng = rng if rng is not None else random.Random()
        self._day_plan: FakerDayPlan | None = None
        self._active: dict[str, _ActiveVisit] = {}
        self._last_anchor_id: str | None = None
        self._current_phase: str = "idle"
        self._midnight_trips_tonight: int = 0
        self._midnight_trip_ordinal: int | None = None

    @property
    def day_plan(self) -> FakerDayPlan | None:
        """Return the active daily jittered schedule (if generated)."""
        return self._day_plan

    def reset(self) -> None:
        """Clear runtime state when Faker Mode is turned off."""
        self._active.clear()
        self._last_anchor_id = None
        self._current_phase = "idle"
        self._midnight_trips_tonight = 0
        self._midnight_trip_ordinal = None

    def _ensure_day_plan(self, now_local: datetime) -> FakerDayPlan:
        ordinal = now_local.toordinal()
        if self._day_plan is None or self._day_plan.ordinal != ordinal:
            morning_start = self._rng.uniform(6.4, 7.3)  # 06:24 .. 07:18
            morning_end = self._rng.uniform(8.0, 9.1)  # 08:00 .. 09:06
            evening_start = self._rng.uniform(16.7, 17.9)  # 16:42 .. 17:54
            bedtime_start = self._rng.uniform(21.75, 22.85)  # 21:45 .. 22:51
            sleep_hour = bedtime_start + self._rng.uniform(0.45, 0.95)  # +27..57 min
            max_midnight_trips = self._rng.randint(1, 2)
            self._day_plan = FakerDayPlan(
                ordinal=ordinal,
                morning_start=morning_start,
                morning_end=morning_end,
                evening_start=evening_start,
                bedtime_start=bedtime_start,
                sleep_hour=sleep_hour,
                max_midnight_trips=max_midnight_trips,
            )
        return self._day_plan

    @staticmethod
    def _eligible_rooms(rooms: list[FakerRoomInfo]) -> list[FakerRoomInfo]:
        lit_candidates = [r for r in rooms if r.has_lights and not r.explicitly_excluded]
        if not lit_candidates:
            return []
        non_excluded = [r for r in lit_candidates if r.role != ROOM_ROLE_EXCLUDED]
        # Fall back to all non-explicitly-excluded rooms with lights so single-room
        # test setups still function even if named "Server" or similar.
        return non_excluded if non_excluded else lit_candidates

    def _mood_for_role(self, role: str, phase: str) -> str:
        if phase == "midnight_trip":
            return MOOD_NIGHT
        if phase == "morning":
            if role == ROOM_ROLE_KITCHEN:
                return self._rng.choice([MOOD_COOK, MOOD_AUTO, MOOD_DAY])
            if role == ROOM_ROLE_BATHROOM:
                return self._rng.choice([MOOD_AUTO, MOOD_DAY])
            return self._rng.choice([MOOD_AUTO, MOOD_DAY])
        if phase == "afternoon":
            if role == ROOM_ROLE_OFFICE:
                return self._rng.choice([MOOD_FOCUS, MOOD_AUTO])
            if role == ROOM_ROLE_KITCHEN:
                return self._rng.choice([MOOD_AUTO, MOOD_COOK])
            return self._rng.choice([MOOD_AUTO, MOOD_DAY])
        if phase == "bedtime":
            if role == ROOM_ROLE_BEDROOM:
                return MOOD_RELAX
            if role == ROOM_ROLE_BATHROOM:
                return self._rng.choice([MOOD_AUTO, MOOD_RELAX])
            if role == ROOM_ROLE_HALLWAY:
                return self._rng.choice([MOOD_AUTO, MOOD_NIGHT])
            return MOOD_RELAX
        # Evening
        if role == ROOM_ROLE_LIVING:
            return self._rng.choice([MOOD_RELAX, MOOD_AUTO, MOOD_MOVIE])
        if role == ROOM_ROLE_KITCHEN:
            return self._rng.choice([MOOD_DINNER, MOOD_COOK, MOOD_AUTO])
        if role == ROOM_ROLE_OFFICE:
            return self._rng.choice([MOOD_FOCUS, MOOD_AUTO])
        if role == ROOM_ROLE_BEDROOM:
            return MOOD_RELAX
        if role == ROOM_ROLE_HALLWAY:
            return MOOD_AUTO
        if role == ROOM_ROLE_BATHROOM:
            return self._rng.choice([MOOD_AUTO, MOOD_RELAX])
        return self._rng.choice([MOOD_AUTO, MOOD_RELAX])

    @staticmethod
    def _is_daylight_standby(
        eligible: list[FakerRoomInfo],
        sun_elevation: float | None,
    ) -> bool:
        if sun_elevation is None or sun_elevation <= 6.0:
            return False
        return not (
            sun_elevation <= 14.0 and any(not r.daylight_sufficient for r in eligible)
        )

    def _determine_phase(
        self,
        local_hour: float,
        plan: FakerDayPlan,
        eligible: list[FakerRoomInfo],
        sun_elevation: float | None,
    ) -> str:
        # Sleep window wraps across midnight (sleep_hour..24 or 0..morning_start)
        if local_hour >= plan.sleep_hour or local_hour < plan.morning_start:
            return "sleep"
        if self._is_daylight_standby(eligible, sun_elevation):
            return "daylight_standby"
        if local_hour < plan.morning_end:
            return "morning"
        if local_hour < plan.evening_start:
            return "afternoon"
        if local_hour < plan.bedtime_start:
            return "evening"
        return "bedtime"

    def _pick_room(
        self,
        candidates: list[FakerRoomInfo],
        *,
        avoid_id: str | None = None,
    ) -> FakerRoomInfo | None:
        if not candidates:
            return None
        if avoid_id and len(candidates) > 1:
            filtered = [r for r in candidates if r.entry_id != avoid_id]
            if filtered:
                return self._rng.choice(filtered)
        return self._rng.choice(candidates)

    def _enforce_concurrency(self, by_id: dict[str, FakerRoomInfo]) -> None:
        non_hall = [
            (rid, visit)
            for rid, visit in self._active.items()
            if rid in by_id and by_id[rid].role != ROOM_ROLE_HALLWAY
        ]
        if len(non_hall) <= _MAX_NON_HALLWAY_CONCURRENT:
            return
        # Keep anchor visits first, then longest-remaining visits
        non_hall.sort(key=lambda item: (item[1].is_anchor, item[1].expires_ts), reverse=True)
        for rid, _visit in non_hall[_MAX_NON_HALLWAY_CONCURRENT:]:
            self._active.pop(rid, None)

    def _add_hallway_transition(
        self,
        by_id: dict[str, FakerRoomInfo],
        eligible: list[FakerRoomInfo],
        now_ts: float,
        phase: str,
    ) -> None:
        hallways = [r for r in eligible if r.role == ROOM_ROLE_HALLWAY]
        if not hallways:
            return
        hall = self._rng.choice(hallways)
        if hall.entry_id in self._active:
            return
        dwell_s = self._rng.uniform(90.0, 210.0)  # 1.5 .. 3.5 min
        self._active[hall.entry_id] = _ActiveVisit(
            mood=self._mood_for_role(ROOM_ROLE_HALLWAY, phase),
            expires_ts=now_ts + dwell_s,
            is_anchor=False,
        )
        _ = by_id  # keep signature explicit

    def _build_summary(
        self,
        phase: str,
        by_id: dict[str, FakerRoomInfo],
    ) -> str:
        phase_labels = {
            "idle": "No eligible rooms",
            "daylight_standby": "Daylight standby",
            "morning": "Morning routine",
            "afternoon": "Afternoon presence",
            "evening": "Evening activity",
            "bedtime": "Bedtime wind-down",
            "sleep": "Night sleep (quiet)",
            "midnight_trip": "Late-night trip",
        }
        label = phase_labels.get(phase, phase)
        if not self._active:
            return label
        parts = [
            f"{by_id[rid].name} ({visit.mood})"
            for rid, visit in self._active.items()
            if rid in by_id
        ]
        return f"{label}: {', '.join(parts)}" if parts else label

    def _clamp_next_delay(self, now_ts: float, candidate_s: float) -> float:
        delay = candidate_s
        if self._active:
            soonest = min(v.expires_ts - now_ts for v in self._active.values())
            delay = min(delay, soonest)
        return max(_MIN_STEP_SECONDS, min(_MAX_STEP_SECONDS, round(delay, 1)))

    def step(
        self,
        *,
        now_local: datetime,
        now_ts: float,
        rooms: list[FakerRoomInfo],
        sun_elevation: float | None,
    ) -> FakerAction:
        """Advance presence simulation and return desired active room moods."""
        eligible = self._eligible_rooms(rooms)
        if not eligible:
            self._active.clear()
            self._current_phase = "idle"
            return FakerAction(
                phase="idle",
                active_rooms={},
                next_step_seconds=_DAYLIGHT_STANDBY_SECONDS,
                summary="No eligible rooms",
            )

        by_id = {r.entry_id: r for r in eligible}
        # Prune visits for detached or newly-excluded rooms
        for rid in list(self._active):
            if rid not in by_id or self._active[rid].expires_ts <= now_ts:
                self._active.pop(rid, None)

        plan = self._ensure_day_plan(now_local)
        local_hour = now_local.hour + now_local.minute / 60.0 + now_local.second / 3600.0
        phase = self._determine_phase(local_hour, plan, eligible, sun_elevation)

        # Track midnight-trip counter per sleep cycle (reset after morning wakes up)
        if phase != "sleep":
            self._midnight_trips_tonight = 0
            self._midnight_trip_ordinal = None
        else:
            night_key = plan.ordinal if local_hour < plan.morning_start else plan.ordinal + 1
            if self._midnight_trip_ordinal != night_key:
                self._midnight_trip_ordinal = night_key
                self._midnight_trips_tonight = 0

        prev_phase = self._current_phase
        self._current_phase = phase

        # Clear stale rooms when transitioning into quiet/daylight phases
        if phase == "daylight_standby":
            self._active.clear()
            return FakerAction(
                phase="daylight_standby",
                active_rooms={},
                next_step_seconds=_DAYLIGHT_STANDBY_SECONDS,
                summary=self._build_summary("daylight_standby", by_id),
            )

        if phase == "sleep":
            # Keep an in-progress midnight trip running until it expires
            if self._active:
                active_map = {rid: v.mood for rid, v in self._active.items()}
                return FakerAction(
                    phase="midnight_trip",
                    active_rooms=active_map,
                    next_step_seconds=self._clamp_next_delay(now_ts, 300.0),
                    summary=self._build_summary("midnight_trip", by_id),
                )

            in_midnight_window = 0.5 <= local_hour < max(0.75, plan.morning_start - 0.5)
            if (
                in_midnight_window
                and self._midnight_trips_tonight < plan.max_midnight_trips
                and self._rng.random() < 0.18
            ):
                trip_candidates = [
                    r
                    for r in eligible
                    if r.role in (ROOM_ROLE_BATHROOM, ROOM_ROLE_HALLWAY, ROOM_ROLE_KITCHEN)
                ]
                if not trip_candidates:
                    trip_candidates = [r for r in eligible if r.role != ROOM_ROLE_BEDROOM]
                if trip_candidates:
                    chosen = self._rng.choice(trip_candidates)
                    dwell_s = self._rng.uniform(120.0, 270.0)  # 2 .. 4.5 min
                    self._active[chosen.entry_id] = _ActiveVisit(
                        mood=MOOD_NIGHT,
                        expires_ts=now_ts + dwell_s,
                        is_anchor=False,
                    )
                    # Optional brief hallway accompaniment
                    hallways = [
                        r
                        for r in eligible
                        if r.role == ROOM_ROLE_HALLWAY and r.entry_id != chosen.entry_id
                    ]
                    if hallways and chosen.role != ROOM_ROLE_HALLWAY and self._rng.random() < 0.65:
                        hall = self._rng.choice(hallways)
                        self._active[hall.entry_id] = _ActiveVisit(
                            mood=MOOD_NIGHT,
                            expires_ts=now_ts + min(dwell_s, self._rng.uniform(90.0, 180.0)),
                            is_anchor=False,
                        )
                    self._midnight_trips_tonight += 1
                    active_map = {rid: v.mood for rid, v in self._active.items()}
                    return FakerAction(
                        phase="midnight_trip",
                        active_rooms=active_map,
                        next_step_seconds=self._clamp_next_delay(now_ts, dwell_s),
                        summary=self._build_summary("midnight_trip", by_id),
                    )

            return FakerAction(
                phase="sleep",
                active_rooms={},
                next_step_seconds=self._rng.uniform(900.0, 2100.0),  # 15 .. 35 min
                summary=self._build_summary("sleep", by_id),
            )

        # On major phase shift (e.g. evening -> bedtime), drop incompatible anchor visits
        if prev_phase != phase and prev_phase != "idle":
            if phase == "bedtime":
                for rid in list(self._active):
                    if by_id[rid].role not in (
                        ROOM_ROLE_BEDROOM,
                        ROOM_ROLE_BATHROOM,
                        ROOM_ROLE_HALLWAY,
                    ):
                        self._active.pop(rid, None)
            elif phase == "morning":
                self._active.clear()

        if phase == "morning":
            next_wake = self._step_morning(eligible, by_id, now_ts)
        elif phase == "afternoon":
            next_wake = self._step_afternoon(eligible, by_id, now_ts)
        elif phase == "bedtime":
            next_wake = self._step_bedtime(eligible, by_id, now_ts)
        else:
            next_wake = self._step_evening(eligible, by_id, now_ts)

        self._enforce_concurrency(by_id)
        active_map = {rid: v.mood for rid, v in self._active.items()}
        return FakerAction(
            phase=phase,
            active_rooms=active_map,
            next_step_seconds=self._clamp_next_delay(now_ts, next_wake),
            summary=self._build_summary(phase, by_id),
        )

    def _step_morning(
        self,
        eligible: list[FakerRoomInfo],
        by_id: dict[str, FakerRoomInfo],
        now_ts: float,
    ) -> float:
        preferred = [
            r
            for r in eligible
            if r.role
            in (ROOM_ROLE_BEDROOM, ROOM_ROLE_BATHROOM, ROOM_ROLE_KITCHEN, ROOM_ROLE_HALLWAY)
        ] or eligible
        non_hall = [r for r in preferred if r.role != ROOM_ROLE_HALLWAY] or preferred

        if not any(by_id[rid].role != ROOM_ROLE_HALLWAY for rid in self._active):
            room = self._pick_room(non_hall, avoid_id=self._last_anchor_id)
            if room is not None:
                dwell_s = self._rng.uniform(240.0, 900.0)  # 4 .. 15 min
                self._active[room.entry_id] = _ActiveVisit(
                    mood=self._mood_for_role(room.role, "morning"),
                    expires_ts=now_ts + dwell_s,
                    is_anchor=True,
                )
                if self._last_anchor_id and self._last_anchor_id != room.entry_id:
                    self._add_hallway_transition(by_id, eligible, now_ts, "morning")
                self._last_anchor_id = room.entry_id
        elif len(self._active) < 2 and self._rng.random() < 0.45:
            secondary_pool = [r for r in preferred if r.entry_id not in self._active]
            room = self._pick_room(secondary_pool)
            if room is not None:
                dwell_s = (
                    self._rng.uniform(90.0, 240.0)
                    if room.role == ROOM_ROLE_HALLWAY
                    else self._rng.uniform(240.0, 600.0)
                )
                self._active[room.entry_id] = _ActiveVisit(
                    mood=self._mood_for_role(room.role, "morning"),
                    expires_ts=now_ts + dwell_s,
                    is_anchor=False,
                )
        return self._rng.uniform(240.0, 600.0)  # 4 .. 10 min

    def _step_afternoon(
        self,
        eligible: list[FakerRoomInfo],
        by_id: dict[str, FakerRoomInfo],
        now_ts: float,
    ) -> float:
        preferred = [
            r
            for r in eligible
            if r.role in (ROOM_ROLE_OFFICE, ROOM_ROLE_KITCHEN, ROOM_ROLE_LIVING, ROOM_ROLE_GENERAL)
        ] or eligible
        if not self._active:
            # Allow occasional quiet gaps during gloomy daytime
            if self._last_anchor_id is not None and self._rng.random() < 0.30:
                self._last_anchor_id = None
                return self._rng.uniform(360.0, 840.0)
            room = self._pick_room(preferred, avoid_id=self._last_anchor_id)
            if room is not None:
                dwell_s = self._rng.uniform(600.0, 1800.0)  # 10 .. 30 min
                self._active[room.entry_id] = _ActiveVisit(
                    mood=self._mood_for_role(room.role, "afternoon"),
                    expires_ts=now_ts + dwell_s,
                    is_anchor=True,
                )
                self._last_anchor_id = room.entry_id
        return self._rng.uniform(300.0, 660.0)  # 5 .. 11 min

    def _step_evening(
        self,
        eligible: list[FakerRoomInfo],
        by_id: dict[str, FakerRoomInfo],
        now_ts: float,
    ) -> float:
        anchors = [
            r
            for r in eligible
            if r.role in (ROOM_ROLE_LIVING, ROOM_ROLE_KITCHEN, ROOM_ROLE_OFFICE)
        ]
        if not anchors:
            anchors = [r for r in eligible if r.role != ROOM_ROLE_HALLWAY] or eligible

        has_anchor = any(v.is_anchor for v in self._active.values())
        if not has_anchor:
            chosen = self._pick_room(anchors, avoid_id=self._last_anchor_id)
            if chosen is not None:
                prev_anchor = self._last_anchor_id
                dwell_s = self._rng.uniform(1080.0, 2700.0)  # 18 .. 45 min
                self._active[chosen.entry_id] = _ActiveVisit(
                    mood=self._mood_for_role(chosen.role, "evening"),
                    expires_ts=now_ts + dwell_s,
                    is_anchor=True,
                )
                if prev_anchor and prev_anchor != chosen.entry_id:
                    self._add_hallway_transition(by_id, eligible, now_ts, "evening")
                self._last_anchor_id = chosen.entry_id
        else:
            # Chance of an overlapping brief secondary visit mid-stay
            non_hall_active = sum(
                1 for rid in self._active if by_id[rid].role != ROOM_ROLE_HALLWAY
            )
            if self._rng.random() < 0.45:
                secondary_pool = [
                    r
                    for r in eligible
                    if r.entry_id not in self._active
                    and r.role in (ROOM_ROLE_BATHROOM, ROOM_ROLE_KITCHEN, ROOM_ROLE_HALLWAY)
                ]
                if non_hall_active >= _MAX_NON_HALLWAY_CONCURRENT:
                    secondary_pool = [
                        r for r in secondary_pool if r.role == ROOM_ROLE_HALLWAY
                    ]
                if secondary_pool:
                    sec = self._rng.choice(secondary_pool)
                    if sec.role == ROOM_ROLE_HALLWAY:
                        sec_dwell = self._rng.uniform(90.0, 240.0)  # 1.5 .. 4 min
                    elif sec.role == ROOM_ROLE_BATHROOM:
                        sec_dwell = self._rng.uniform(180.0, 540.0)  # 3 .. 9 min
                    else:
                        sec_dwell = self._rng.uniform(240.0, 720.0)  # 4 .. 12 min
                    self._active[sec.entry_id] = _ActiveVisit(
                        mood=self._mood_for_role(sec.role, "evening"),
                        expires_ts=now_ts + sec_dwell,
                        is_anchor=False,
                    )

        return self._rng.uniform(240.0, 660.0)  # 4 .. 11 min

    def _step_bedtime(
        self,
        eligible: list[FakerRoomInfo],
        by_id: dict[str, FakerRoomInfo],
        now_ts: float,
    ) -> float:
        bedrooms = [r for r in eligible if r.role == ROOM_ROLE_BEDROOM]
        wind_down = bedrooms or [
            r for r in eligible if r.role in (ROOM_ROLE_LIVING, ROOM_ROLE_GENERAL)
        ] or eligible

        has_anchor = any(v.is_anchor for v in self._active.values())
        if not has_anchor:
            chosen = self._pick_room(wind_down, avoid_id=self._last_anchor_id)
            if chosen is not None:
                prev_anchor = self._last_anchor_id
                dwell_s = self._rng.uniform(600.0, 1500.0)  # 10 .. 25 min
                self._active[chosen.entry_id] = _ActiveVisit(
                    mood=self._mood_for_role(chosen.role, "bedtime"),
                    expires_ts=now_ts + dwell_s,
                    is_anchor=True,
                )
                if prev_anchor and prev_anchor != chosen.entry_id:
                    self._add_hallway_transition(by_id, eligible, now_ts, "bedtime")
                self._last_anchor_id = chosen.entry_id
        elif self._rng.random() < 0.45:
            extras = [
                r
                for r in eligible
                if r.entry_id not in self._active
                and r.role in (ROOM_ROLE_BATHROOM, ROOM_ROLE_HALLWAY)
            ]
            if extras:
                sec = self._rng.choice(extras)
                dwell_s = (
                    self._rng.uniform(90.0, 210.0)
                    if sec.role == ROOM_ROLE_HALLWAY
                    else self._rng.uniform(180.0, 480.0)
                )
                self._active[sec.entry_id] = _ActiveVisit(
                    mood=self._mood_for_role(sec.role, "bedtime"),
                    expires_ts=now_ts + dwell_s,
                    is_anchor=False,
                )

        return self._rng.uniform(240.0, 540.0)  # 4 .. 9 min
