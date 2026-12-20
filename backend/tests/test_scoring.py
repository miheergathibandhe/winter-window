"""Unit tests for Winter Window scoring, ground calibration, fog persistence, and corridor ranking."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from scoring import (  # noqa: E402
    IST,
    classify_pm25,
    classify_visibility,
    rank_corridor_route,
    rank_next_12_hours,
    score_hour,
)


def _make_hours(
    start: datetime,
    pairs: list[tuple[float | None, float | None]],
    wind: float = 4.0,
    humidity: float = 91.0,
) -> list[dict]:
    rows = []
    for i, (vis_km, pm25) in enumerate(pairs):
        ts = (start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M")
        rows.append(
            {
                "time": ts,
                "visibilityKm": vis_km,
                "pm25": pm25,
                "windSpeedKmh": wind,
                "humidityPct": humidity,
            }
        )
    return rows


class TestClassificationAndScoring(unittest.TestCase):
    def test_boundaries(self) -> None:
        self.assertEqual(classify_visibility(0.99), "bad")
        self.assertEqual(classify_visibility(1.0), "cautious")
        self.assertEqual(classify_visibility(5.0), "cautious")
        self.assertEqual(classify_visibility(5.01), "good")

        self.assertEqual(classify_pm25(59.9), "good")
        self.assertEqual(classify_pm25(60.0), "cautious")
        self.assertEqual(classify_pm25(100.0), "cautious")
        self.assertEqual(classify_pm25(100.1), "bad")

    def test_full_matrix_and_missing(self) -> None:
        self.assertEqual(score_hour(6.0, 40.0)["score"], 100)
        self.assertEqual(score_hour(6.0, 80.0)["score"], 80)
        self.assertEqual(score_hour(3.0, 40.0)["score"], 80)
        self.assertEqual(score_hour(3.0, 80.0)["score"], 65)
        self.assertEqual(score_hour(6.0, 140.0)["score"], 55)
        self.assertEqual(score_hour(0.5, 40.0)["score"], 50)
        self.assertEqual(score_hour(3.0, 140.0)["score"], 40)
        self.assertEqual(score_hour(0.5, 80.0)["score"], 40)
        self.assertEqual(score_hour(0.5, 180.0)["score"], 20)
        self.assertEqual(score_hour(None, 40.0)["status"], "missing")
        self.assertEqual(score_hour(4.0, None)["status"], "missing")


class TestNext12HoursAndCalibration(unittest.TestCase):
    def test_slices_from_current_ist_hour_not_midnight(self) -> None:
        midnight = datetime(2026, 12, 19, 0, 0, tzinfo=IST)
        now = datetime(2026, 12, 19, 7, 25, tzinfo=IST)
        pairs = [(0.2, 300.0)] * 7 + [(3.0, 75.0)] * 13
        result = rank_next_12_hours(_make_hours(midnight, pairs), now_ist=now)

        self.assertEqual(len(result["hours"]), 12)
        self.assertEqual(result["hours"][0]["hourLabel"], "07:00")
        self.assertEqual(result["fogPersistence"]["level"], "high")

    def test_ground_calibration_anchors_now_and_decays(self) -> None:
        now = datetime(2026, 12, 19, 8, 0, tzinfo=IST)
        # CAMS model says 50 ug/m3 ("good"), while ground station measures 150 ("bad").
        pairs = [(6.0, 50.0)] * 12
        station = {
            "stationName": "Anand Vihar",
            "provider": "CPCB",
            "distanceKm": 3.1,
            "pm25": 150.0,
            "measuredAt": "2026-12-19T08:00",
        }
        result = rank_next_12_hours(_make_hours(now, pairs), now_ist=now, ground_station=station)

        self.assertEqual(result["calibration"]["status"], "anchored_live")
        self.assertEqual(result["calibration"]["divergenceRatio"], 3.0)
        # Hour 0 should be anchored to ~150 while hour 11 decays toward 50.
        self.assertEqual(result["hours"][0]["pm25"], 150.0)
        self.assertEqual(result["hours"][0]["modelPm25"], 50.0)
        self.assertLess(result["hours"][11]["pm25"], 70.0)
        # Near-term anchored hours are bad -> wait for later hours as calibration decays.
        self.assertEqual(result["verdict"]["code"], "wait")

    def test_demo_missing_and_divergence_flags(self) -> None:
        now = datetime(2026, 12, 19, 9, 0, tzinfo=IST)
        pairs = [(4.0, 70.0)] * 12
        result = rank_next_12_hours(
            _make_hours(now, pairs),
            now_ist=now,
            demo_missing=True,
            demo_divergence=True,
        )
        self.assertTrue(result["summary"]["demoMissingApplied"])
        self.assertTrue(result["summary"]["demoDivergenceApplied"])
        self.assertEqual(result["calibration"]["status"], "demo_simulated")
        self.assertEqual(result["summary"]["excludedHours"], 2)


class TestCorridorRouting(unittest.TestCase):
    def test_time_shifted_corridor_bottleneck(self) -> None:
        now = datetime(2026, 12, 19, 7, 0, tzinfo=IST)
        # Origin is clear all morning (100), Destination is foggy until 10:00 (20 -> 100 at 10:00).
        origin_pairs = [(6.5, 45.0)] * 15
        dest_pairs = [(0.5, 190.0)] * 3 + [(6.5, 45.0)] * 12

        result = rank_corridor_route(
            _make_hours(now, origin_pairs),
            _make_hours(now, dest_pairs),
            origin_name="Delhi",
            dest_name="Chandigarh",
            travel_hours=2,
            distance_km=245.0,
            now_ist=now,
        )

        # Departing at 07:00 arrives at 09:00 (dest still bad=20); departing 08:00 arrives 10:00 (good=100).
        self.assertEqual(result["hours"][0]["score"], 20)
        self.assertEqual(result["hours"][0]["arrivalHourLabel"], "09:00")
        self.assertEqual(result["hours"][1]["score"], 100)
        self.assertEqual(result["hours"][2]["score"], 100)
        self.assertEqual(result["verdict"]["code"], "wait")
        self.assertEqual(result["verdict"]["bestWindow"]["label"], "08:00 - 10:00")
        self.assertIsNone(result["routeInfo"]["gridNote"])

    def test_nearby_corridor_surfaces_cams_grid_note(self) -> None:
        now = datetime(2026, 12, 19, 7, 0, tzinfo=IST)
        pairs = [(3.0, 80.0)] * 15
        result = rank_corridor_route(
            _make_hours(now, pairs),
            _make_hours(now, pairs),
            origin_name="Delhi",
            dest_name="Noida",
            travel_hours=1,
            distance_km=18.5,
            now_ist=now,
        )
        self.assertIsNotNone(result["routeInfo"]["gridNote"])
        self.assertIn("45 km", result["routeInfo"]["gridNote"])


if __name__ == "__main__":
    unittest.main()
