"""Deterministic unit tests for the pure-Python FakerEngine presence simulator."""

from __future__ import annotations

import random
import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from custom_components.lumina_mood.const import (
    MOOD_AUTO,
    MOOD_COOK,
    MOOD_DAY,
    MOOD_DINNER,
    MOOD_FOCUS,
    MOOD_MOVIE,
    MOOD_NIGHT,
    MOOD_RELAX,
    MOODS_LIST,
)
from custom_components.lumina_mood.faker import (
    ROOM_ROLE_BATHROOM,
    ROOM_ROLE_BEDROOM,
    ROOM_ROLE_EXCLUDED,
    ROOM_ROLE_GENERAL,
    ROOM_ROLE_HALLWAY,
    ROOM_ROLE_KITCHEN,
    ROOM_ROLE_LIVING,
    ROOM_ROLE_OFFICE,
    FakerEngine,
    FakerRoomInfo,
    classify_faker_room,
)


def _sample_rooms() -> list[FakerRoomInfo]:
    return [
        FakerRoomInfo("r_living", "Wohnzimmer", ROOM_ROLE_LIVING),
        FakerRoomInfo("r_kitchen", "Wohnküche", ROOM_ROLE_KITCHEN),
        FakerRoomInfo("r_bedroom", "Schlafzimmer", ROOM_ROLE_BEDROOM),
        FakerRoomInfo("r_closet", "Ankleide", ROOM_ROLE_BEDROOM),
        FakerRoomInfo("r_bath", "Grosses Badezimmer", ROOM_ROLE_BATHROOM),
        FakerRoomInfo("r_office", "Office", ROOM_ROLE_OFFICE),
        FakerRoomInfo("r_hall", "Eingang", ROOM_ROLE_HALLWAY),
        FakerRoomInfo("r_server", "Server", ROOM_ROLE_EXCLUDED),
    ]


class TestFakerClassification(unittest.TestCase):
    """Tests for semantic room role classification (English & German)."""

    def test_german_and_english_room_names(self) -> None:
        self.assertEqual(classify_faker_room("Wohnzimmer", ("living_room",)), ROOM_ROLE_LIVING)
        self.assertEqual(classify_faker_room("Wohnküche", ("kuche", "esszimmer")), ROOM_ROLE_KITCHEN)
        self.assertEqual(classify_faker_room("Schlafzimmer", ("bedroom",)), ROOM_ROLE_BEDROOM)
        self.assertEqual(classify_faker_room("Ankleide", ("ankleide",)), ROOM_ROLE_BEDROOM)
        self.assertEqual(classify_faker_room("Grosses Badezimmer", ("badezimmer",)), ROOM_ROLE_BATHROOM)
        self.assertEqual(classify_faker_room("Kleines Bad", ("kleines_badezimmer",)), ROOM_ROLE_BATHROOM)
        self.assertEqual(classify_faker_room("Office", ("office",)), ROOM_ROLE_OFFICE)
        self.assertEqual(classify_faker_room("Büro", ()), ROOM_ROLE_OFFICE)
        self.assertEqual(classify_faker_room("Eingang", ("eingang",)), ROOM_ROLE_HALLWAY)
        self.assertEqual(classify_faker_room("Gang", ("gang",)), ROOM_ROLE_HALLWAY)
        self.assertEqual(classify_faker_room("Server", ("server",)), ROOM_ROLE_EXCLUDED)
        self.assertEqual(classify_faker_room("Keller", ()), ROOM_ROLE_EXCLUDED)
        self.assertEqual(classify_faker_room("Storage", ()), ROOM_ROLE_EXCLUDED)
        self.assertEqual(classify_faker_room("Garage", ()), ROOM_ROLE_EXCLUDED)
        self.assertEqual(classify_faker_room("Void", ("void",)), ROOM_ROLE_EXCLUDED)
        self.assertEqual(classify_faker_room("Gallery", ()), ROOM_ROLE_GENERAL)


class TestFakerEngine(unittest.TestCase):
    """Deterministic behavior tests for FakerEngine."""

    def test_empty_and_all_explicitly_excluded(self) -> None:
        engine = FakerEngine(random.Random(42))
        action = engine.step(
            now_local=datetime(2026, 12, 21, 20, 0),
            now_ts=100.0,
            rooms=[],
            sun_elevation=-20.0,
        )
        self.assertEqual(action.phase, "idle")
        self.assertEqual(action.active_rooms, {})
        self.assertEqual(action.next_step_seconds, 300.0)

        only_excluded = [
            FakerRoomInfo(
                "r1", "Living Room", ROOM_ROLE_LIVING, explicitly_excluded=True
            )
        ]
        action2 = engine.step(
            now_local=datetime(2026, 12, 21, 20, 0),
            now_ts=200.0,
            rooms=only_excluded,
            sun_elevation=-20.0,
        )
        self.assertEqual(action2.phase, "idle")
        self.assertEqual(action2.active_rooms, {})

    def test_single_excluded_named_room_fallback(self) -> None:
        """If every room with lights is only name-classified excluded, still simulate it."""
        engine = FakerEngine(random.Random(7))
        rooms = [FakerRoomInfo("r_srv", "Server", ROOM_ROLE_EXCLUDED, has_lights=True)]
        action = engine.step(
            now_local=datetime(2026, 12, 21, 19, 30),
            now_ts=1000.0,
            rooms=rooms,
            sun_elevation=-15.0,
        )
        self.assertEqual(action.phase, "evening")
        self.assertIn("r_srv", action.active_rooms)
        self.assertIn(action.active_rooms["r_srv"], MOODS_LIST)

    def test_daylight_standby_vs_gloomy_afternoon(self) -> None:
        engine = FakerEngine(random.Random(101))
        rooms = _sample_rooms()

        # Bright sunny midday -> standby
        sunny = engine.step(
            now_local=datetime(2026, 6, 21, 13, 0),
            now_ts=100.0,
            rooms=[FakerRoomInfo(**{**r.__dict__, "daylight_sufficient": True}) for r in rooms],
            sun_elevation=45.0,
        )
        self.assertEqual(sunny.phase, "daylight_standby")
        self.assertEqual(sunny.active_rooms, {})
        self.assertEqual(sunny.next_step_seconds, 300.0)

        # Low overcast afternoon with dark indoor rooms -> simulated afternoon presence
        gloomy_rooms = [
            FakerRoomInfo(**{**r.__dict__, "daylight_sufficient": False}) for r in rooms
        ]
        gloomy = engine.step(
            now_local=datetime(2026, 12, 21, 14, 0),
            now_ts=500.0,
            rooms=gloomy_rooms,
            sun_elevation=11.0,
        )
        self.assertEqual(gloomy.phase, "afternoon")
        self.assertTrue(gloomy.active_rooms)
        self.assertNotIn("r_server", gloomy.active_rooms)
        for mood in gloomy.active_rooms.values():
            self.assertIn(mood, (MOOD_AUTO, MOOD_DAY, MOOD_FOCUS, MOOD_COOK))

    def test_evening_anchor_transitions_and_concurrency_cap(self) -> None:
        engine = FakerEngine(random.Random(2026))
        rooms = _sample_rooms()
        by_id = {r.entry_id: r for r in rooms}
        now_ts = 1000.0
        saw_hallway_transition = False
        saw_overlap = False
        seen_anchors: set[str] = set()

        for step_idx in range(40):
            action = engine.step(
                now_local=datetime(2026, 12, 21, 19, 30),
                now_ts=now_ts,
                rooms=rooms,
                sun_elevation=-25.0,
            )
            self.assertEqual(action.phase, "evening")
            self.assertNotIn("r_server", action.active_rooms)
            self.assertGreaterEqual(action.next_step_seconds, 60.0)
            self.assertLessEqual(action.next_step_seconds, 2100.0)

            non_hall = [
                rid for rid in action.active_rooms if by_id[rid].role != ROOM_ROLE_HALLWAY
            ]
            self.assertLessEqual(len(non_hall), 2, f"Too many lit rooms at step {step_idx}")
            if len(non_hall) >= 2:
                saw_overlap = True
            if "r_hall" in action.active_rooms and len(action.active_rooms) >= 2:
                saw_hallway_transition = True

            for rid, mood in action.active_rooms.items():
                role = by_id[rid].role
                if role == ROOM_ROLE_LIVING:
                    self.assertIn(mood, (MOOD_RELAX, MOOD_AUTO, MOOD_MOVIE))
                    seen_anchors.add(rid)
                elif role == ROOM_ROLE_KITCHEN:
                    self.assertIn(mood, (MOOD_DINNER, MOOD_COOK, MOOD_AUTO))
                    seen_anchors.add(rid)
                elif role == ROOM_ROLE_OFFICE:
                    self.assertIn(mood, (MOOD_FOCUS, MOOD_AUTO))
                    seen_anchors.add(rid)
                elif role == ROOM_ROLE_HALLWAY:
                    self.assertEqual(mood, MOOD_AUTO)

            now_ts += action.next_step_seconds

        self.assertGreaterEqual(len(seen_anchors), 2)
        self.assertTrue(saw_overlap or saw_hallway_transition)

    def test_bedtime_shifts_to_bedroom_relax(self) -> None:
        engine = FakerEngine(random.Random(17))
        rooms = _sample_rooms()

        # Generate plan first so we land strictly inside [bedtime_start, sleep_hour)
        seed_action = engine.step(
            now_local=datetime(2026, 12, 21, 20, 0),
            now_ts=100.0,
            rooms=rooms,
            sun_elevation=-30.0,
        )
        self.assertEqual(seed_action.phase, "evening")
        plan = engine.day_plan
        assert plan is not None
        bed_h = int(plan.bedtime_start)
        bed_m = int((plan.bedtime_start - bed_h) * 60) + 1
        if bed_m >= 60:
            bed_h += 1
            bed_m -= 60
        action = engine.step(
            now_local=datetime(2026, 12, 21, bed_h, bed_m),
            now_ts=200.0,
            rooms=rooms,
            sun_elevation=-45.0,
        )
        self.assertEqual(action.phase, "bedtime")
        self.assertTrue(
            any(rid in ("r_bedroom", "r_closet") for rid in action.active_rooms),
            f"Expected bedroom/closet in bedtime action: {action}",
        )
        for rid, mood in action.active_rooms.items():
            if rid in ("r_bedroom", "r_closet"):
                self.assertEqual(mood, MOOD_RELAX)

    def test_sleep_and_midnight_trip_never_lights_bedroom_and_respects_cap(self) -> None:
        engine = FakerEngine(random.Random(9))
        rooms = _sample_rooms()
        now_ts = 1000.0
        trips_started = 0
        was_in_trip = False

        for _ in range(120):
            action = engine.step(
                now_local=datetime(2026, 12, 21, 2, 15),
                now_ts=now_ts,
                rooms=rooms,
                sun_elevation=-50.0,
            )
            self.assertIn(action.phase, ("sleep", "midnight_trip"))
            if action.phase == "sleep":
                self.assertEqual(action.active_rooms, {})
                was_in_trip = False
            else:
                if not was_in_trip:
                    trips_started += 1
                    was_in_trip = True
                self.assertNotIn("r_bedroom", action.active_rooms)
                self.assertNotIn("r_closet", action.active_rooms)
                self.assertNotIn("r_server", action.active_rooms)
                for mood in action.active_rooms.values():
                    self.assertEqual(mood, MOOD_NIGHT)
            now_ts += action.next_step_seconds

        plan = engine.day_plan
        assert plan is not None
        self.assertGreaterEqual(trips_started, 1)
        self.assertLessEqual(trips_started, plan.max_midnight_trips)

    def test_daily_jitter_changes_across_dates(self) -> None:
        engine = FakerEngine(random.Random(55))
        rooms = _sample_rooms()

        engine.step(
            now_local=datetime(2026, 12, 21, 20, 0),
            now_ts=100.0,
            rooms=rooms,
            sun_elevation=-25.0,
        )
        plan_day1 = engine.day_plan
        assert plan_day1 is not None

        engine.step(
            now_local=datetime(2026, 12, 22, 20, 0),
            now_ts=200.0,
            rooms=rooms,
            sun_elevation=-25.0,
        )
        plan_day2 = engine.day_plan
        assert plan_day2 is not None

        self.assertNotEqual(plan_day1.ordinal, plan_day2.ordinal)
        self.assertNotEqual(
            (plan_day1.morning_start, plan_day1.evening_start, plan_day1.bedtime_start),
            (plan_day2.morning_start, plan_day2.evening_start, plan_day2.bedtime_start),
        )


if __name__ == "__main__":
    unittest.main()
