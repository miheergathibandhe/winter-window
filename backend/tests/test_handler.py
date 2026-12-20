"""Unit tests for Lambda HTTP routing, DynamoDB board cache, corridor API, and SNS alerts."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from alerts import AlertService  # noqa: E402
from cache import ForecastCache  # noqa: E402
import handler  # noqa: E402
from open_meteo import UpstreamError  # noqa: E402
from scoring import IST  # noqa: E402


def _sample_hourly(base_vis: float = 6.0, base_pm: float = 45.0) -> list[dict]:
    now = datetime.now(IST).replace(minute=0, second=0, microsecond=0)
    rows = []
    for i in range(18):
        ts = (now + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M")
        vis = 0.5 if i < 2 else base_vis
        pm = 150.0 if i < 2 else base_pm
        rows.append(
            {
                "time": ts,
                "visibilityKm": vis,
                "pm25": pm,
                "windSpeedKmh": 4.5,
                "humidityPct": 89.0,
            }
        )
    return rows


class TestLambdaHandler(unittest.TestCase):
    def test_health_and_cities_routes(self) -> None:
        cache = ForecastCache(table_name="")
        resp = handler.lambda_handler(
            {"rawPath": "/health", "requestContext": {"http": {"method": "GET"}}},
            cache=cache,
        )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertEqual(body["status"], "ok")

        cities_resp = handler.lambda_handler(
            {
                "rawPath": "/cities",
                "queryStringParameters": {"q": ""},
                "requestContext": {"http": {"method": "GET"}},
            },
            cache=cache,
        )
        self.assertEqual(cities_resp["statusCode"], 200)
        self.assertGreaterEqual(len(json.loads(cities_resp["body"])["presets"]), 6)

    @patch("handler.fetch_nearest_ground_pm25", return_value=None)
    @patch("handler.fetch_merged_hourly")
    def test_forecast_cache_miss_then_hit_and_corridor(self, mock_fetch, _mock_oaq) -> None:
        mock_fetch.return_value = _sample_hourly()
        cache = ForecastCache(table_name="")
        event = {
            "rawPath": "/forecast",
            "queryStringParameters": {"city": "Delhi"},
            "requestContext": {"http": {"method": "GET"}},
        }

        first = handler.lambda_handler(event, cache=cache)
        self.assertEqual(first["statusCode"], 200)
        first_body = json.loads(first["body"])
        self.assertFalse(first_body["cache"]["hit"])
        self.assertEqual(first_body["verdict"]["code"], "wait")
        self.assertEqual(mock_fetch.call_count, 1)

        second = handler.lambda_handler(event, cache=cache)
        self.assertEqual(second["statusCode"], 200)
        self.assertTrue(json.loads(second["body"])["cache"]["hit"])
        self.assertEqual(mock_fetch.call_count, 1)

        corridor = handler.lambda_handler(
            {
                "rawPath": "/forecast",
                "queryStringParameters": {"city": "Delhi", "destCity": "Chandigarh", "travelHours": "2"},
                "requestContext": {"http": {"method": "GET"}},
            },
            cache=cache,
        )
        self.assertEqual(corridor["statusCode"], 200)
        corridor_body = json.loads(corridor["body"])
        self.assertEqual(corridor_body["mode"], "corridor")
        self.assertEqual(corridor_body["routeInfo"]["travelHours"], 2)

    @patch("handler.fetch_nearest_ground_pm25", return_value=None)
    @patch("handler.fetch_merged_hourly")
    def test_board_route_and_eventbridge_drift(self, mock_fetch, _mock_oaq) -> None:
        mock_fetch.return_value = _sample_hourly()
        cache = ForecastCache(table_name="")
        alerts = AlertService(topic_arn="")

        board_resp = handler.lambda_handler(
            {"rawPath": "/board", "requestContext": {"http": {"method": "GET"}}},
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(board_resp["statusCode"], 200)
        board_body = json.loads(board_resp["body"])
        self.assertGreaterEqual(len(board_body["cities"]), 10)
        self.assertEqual(board_body["cities"][0]["driftNote"], "Baseline snapshot")

        # Second /board call should hit cache cleanly.
        cached_board = handler.lambda_handler(
            {"rawPath": "/board", "requestContext": {"http": {"method": "GET"}}},
            cache=cache,
            alerts=alerts,
        )
        self.assertTrue(json.loads(cached_board["body"])["cache"]["hit"])

    def test_sns_alert_subscribe_and_test_routes(self) -> None:
        cache = ForecastCache(table_name="")
        alerts = AlertService(topic_arn="")

        bad_sub = handler.lambda_handler(
            {
                "rawPath": "/alerts/subscribe",
                "body": json.dumps({"email": "not-an-email", "city": "Delhi"}),
                "requestContext": {"http": {"method": "POST"}},
            },
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(bad_sub["statusCode"], 400)

        long_email_sub = handler.lambda_handler(
            {
                "rawPath": "/alerts/subscribe",
                "body": json.dumps({"email": f'{"a" * 250}@example.edu', "city": "Delhi"}),
                "requestContext": {"http": {"method": "POST"}},
            },
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(long_email_sub["statusCode"], 400)

        long_city_sub = handler.lambda_handler(
            {
                "rawPath": "/alerts/subscribe",
                "body": json.dumps({"email": "student@example.edu", "city": "D" * 101}),
                "requestContext": {"http": {"method": "POST"}},
            },
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(long_city_sub["statusCode"], 400)

        good_sub = handler.lambda_handler(
            {
                "rawPath": "/alerts/subscribe",
                "body": json.dumps({"email": "student@example.edu", "city": "Delhi", "threshold": 60}),
                "requestContext": {"http": {"method": "POST"}},
            },
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(good_sub["statusCode"], 200)
        self.assertEqual(json.loads(good_sub["body"])["status"], "simulated_subscribed")

        test_pub = handler.lambda_handler(
            {
                "rawPath": "/alerts/test",
                "body": json.dumps({"city": "Delhi"}),
                "requestContext": {"http": {"method": "POST"}},
            },
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(test_pub["statusCode"], 200)
        self.assertTrue(json.loads(test_pub["body"])["sent"])

        long_city_test = handler.lambda_handler(
            {
                "rawPath": "/alerts/test",
                "body": json.dumps({"city": "D" * 101}),
                "requestContext": {"http": {"method": "POST"}},
            },
            cache=cache,
            alerts=alerts,
        )
        self.assertEqual(long_city_test["statusCode"], 400)

    @patch("handler.fetch_nearest_ground_pm25", return_value=None)
    @patch("handler.fetch_merged_hourly", side_effect=UpstreamError("timeout"))
    def test_upstream_failure_returns_502(self, _mock_fetch, _mock_oaq) -> None:
        cache = ForecastCache(table_name="")
        resp = handler.lambda_handler(
            {
                "rawPath": "/forecast",
                "queryStringParameters": {"city": "Delhi"},
                "requestContext": {"http": {"method": "GET"}},
            },
            cache=cache,
        )
        self.assertEqual(resp["statusCode"], 502)


if __name__ == "__main__":
    unittest.main()
