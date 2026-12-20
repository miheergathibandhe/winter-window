"""Tests for OpenAQ ground-station reading freshness."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from openaq import fetch_nearest_ground_pm25  # noqa: E402


def _location_payload() -> dict:
    return {
        "results": [
            {
                "id": 123,
                "name": "Test station",
                "coordinates": {"latitude": 28.6, "longitude": 77.2},
                "sensors": [{"id": 456, "parameter": {"id": 2, "name": "pm25"}}],
            }
        ]
    }


def _latest_payload(measured_at: str) -> dict:
    return {
        "results": [
            {
                "sensorsId": 456,
                "value": 125.0,
                "datetime": {"utc": measured_at},
            }
        ]
    }


class TestOpenAqReadingFreshness(unittest.TestCase):
    @patch("openaq._openaq_get")
    def test_rejects_stale_ground_reading(self, mock_get) -> None:
        mock_get.side_effect = [
            _location_payload(),
            _latest_payload("2020-01-01T00:00:00Z"),
        ]

        result = fetch_nearest_ground_pm25(28.6, 77.2, api_key="test-key")

        self.assertIsNone(result)

    @patch("openaq._openaq_get")
    def test_accepts_recent_ground_reading(self, mock_get) -> None:
        measured_at = (
            datetime.now(timezone.utc) - timedelta(minutes=10)
        ).isoformat().replace("+00:00", "Z")
        mock_get.side_effect = [_location_payload(), _latest_payload(measured_at)]

        result = fetch_nearest_ground_pm25(28.6, 77.2, api_key="test-key")

        self.assertIsNotNone(result)
        self.assertEqual(result["pm25"], 125.0)


if __name__ == "__main__":
    unittest.main()
