"""Open-Meteo client for Indian geocoding and parallel visibility, wind, humidity, and PM2.5."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

PRESET_CITIES: list[dict[str, Any]] = [
    {"name": "Delhi", "admin1": "Delhi", "latitude": 28.65195, "longitude": 77.23149, "countryCode": "IN"},
    {"name": "Gurugram", "admin1": "Haryana", "latitude": 28.4601, "longitude": 77.02635, "countryCode": "IN"},
    {"name": "Noida", "admin1": "Uttar Pradesh", "latitude": 28.5355, "longitude": 77.3910, "countryCode": "IN"},
    {"name": "Lucknow", "admin1": "Uttar Pradesh", "latitude": 26.83928, "longitude": 80.92313, "countryCode": "IN"},
    {"name": "Kanpur", "admin1": "Uttar Pradesh", "latitude": 26.46523, "longitude": 80.34975, "countryCode": "IN"},
    {"name": "Patna", "admin1": "Bihar", "latitude": 25.59408, "longitude": 85.13563, "countryCode": "IN"},
    {"name": "Chandigarh", "admin1": "Chandigarh", "latitude": 30.73629, "longitude": 76.7884, "countryCode": "IN"},
    {"name": "Jaipur", "admin1": "Rajasthan", "latitude": 26.91962, "longitude": 75.78781, "countryCode": "IN"},
    {"name": "Amritsar", "admin1": "Punjab", "latitude": 31.63661, "longitude": 74.87476, "countryCode": "IN"},
    {"name": "Kolkata", "admin1": "West Bengal", "latitude": 22.56263, "longitude": 88.36304, "countryCode": "IN"},
    {"name": "Mumbai", "admin1": "Maharashtra", "latitude": 19.07283, "longitude": 72.88261, "countryCode": "IN"},
    {"name": "Bengaluru", "admin1": "Karnataka", "latitude": 12.97194, "longitude": 77.59369, "countryCode": "IN"},
]

SOURCE_METADATA: dict[str, Any] = {
    "geocoding": "Open-Meteo Geocoding API (India countryCode=IN filter)",
    "visibility": "Open-Meteo Weather API (visibility m->km, 10m wind km/h, 2m relative humidity %)",
    "airQuality": "Open-Meteo Air Quality API (CAMS ~45 km global PM2.5 in ug/m3)",
    "groundSensor": "OpenAQ v3 Ground Stations (nearest Indian PM2.5 station bias-anchoring when configured)",
    "caveat": (
        "Global CAMS AQ runs on an ~0.4 deg (~45 km) grid for India and can smooth over street-level "
        "smog spikes and localized radiation fog; always verify local visibility before travel."
    ),
}


class UpstreamError(RuntimeError):
    """Raised when an Open-Meteo endpoint times out or returns invalid data."""


def _fetch_json(base_url: str, params: dict[str, Any], timeout: float = 6.0) -> dict[str, Any]:
    url = f"{base_url}?{urlencode(params)}"
    for attempt in range(3):
        req = Request(url, headers={"User-Agent": "WinterWindow/2.0 (WeMakeDevs-Hackathon)"})
        try:
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise UpstreamError(f"Upstream HTTP {exc.code} from {base_url}") from exc
        except URLError as exc:
            raise UpstreamError(f"Network error contacting {base_url}: {exc.reason}") from exc
        except TimeoutError as exc:
            raise UpstreamError(f"Request timed out for {base_url}") from exc
        except json.JSONDecodeError as exc:
            raise UpstreamError(f"Invalid JSON received from {base_url}") from exc
    raise UpstreamError(f"Request failed after retries for {base_url}")


def normalize_city_slug(name: str) -> str:
    return " ".join(name.strip().lower().split())


def search_indian_cities(query: str, limit: int = 6) -> list[dict[str, Any]]:
    """Return matching Indian cities from Open-Meteo Geocoding (or preset list if empty)."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return PRESET_CITIES[:limit]

    data = _fetch_json(
        GEOCODING_URL,
        {
            "name": cleaned,
            "count": limit,
            "language": "en",
            "format": "json",
            "countryCode": "IN",
        },
    )
    results = data.get("results") or []
    formatted: list[dict[str, Any]] = []
    for item in results:
        if item.get("country_code") and item.get("country_code") != "IN":
            continue
        formatted.append(
            {
                "name": item["name"],
                "admin1": item.get("admin1") or "",
                "latitude": round(float(item["latitude"]), 5),
                "longitude": round(float(item["longitude"]), 5),
                "countryCode": item.get("country_code", "IN"),
            }
        )
    return formatted


def resolve_indian_city(city_name: str) -> dict[str, Any] | None:
    """Resolve a city query to a preset match first, then Open-Meteo Geocoding."""
    slug = normalize_city_slug(city_name)
    if not slug:
        return None

    for preset in PRESET_CITIES:
        if normalize_city_slug(preset["name"]) == slug:
            return dict(preset)

    matches = search_indian_cities(city_name, limit=1)
    return matches[0] if matches else None


def fetch_merged_hourly(latitude: float, longitude: float) -> list[dict[str, Any]]:
    """Fetch visibility, wind, humidity, and PM2.5 in parallel and merge on hourly timestamp."""
    weather_params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "visibility,relative_humidity_2m,wind_speed_10m",
        "timezone": "Asia/Kolkata",
        "forecast_days": 2,
    }
    aq_params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "pm2_5",
        "timezone": "Asia/Kolkata",
        "forecast_days": 2,
    }

    with ThreadPoolExecutor(max_workers=2) as pool:
        weather_future = pool.submit(_fetch_json, WEATHER_URL, weather_params)
        aq_future = pool.submit(_fetch_json, AIR_QUALITY_URL, aq_params)
        weather_data = weather_future.result()
        aq_data = aq_future.result()

    weather_hourly = weather_data.get("hourly") or {}
    aq_hourly = aq_data.get("hourly") or {}

    w_times = weather_hourly.get("time") or []
    w_vis_m = weather_hourly.get("visibility") or []
    w_hum = weather_hourly.get("relative_humidity_2m") or []
    w_wind = weather_hourly.get("wind_speed_10m") or []
    aq_times = aq_hourly.get("time") or []
    aq_pm25 = aq_hourly.get("pm2_5") or []

    pm25_by_time: dict[str, float | None] = {
        ts: (float(val) if val is not None else None) for ts, val in zip(aq_times, aq_pm25)
    }

    weather_by_time: dict[str, dict[str, float | None]] = {}
    for idx, ts in enumerate(w_times):
        vis_m = w_vis_m[idx] if idx < len(w_vis_m) else None
        hum = w_hum[idx] if idx < len(w_hum) else None
        wind = w_wind[idx] if idx < len(w_wind) else None
        weather_by_time[ts] = {
            "visibilityKm": round(float(vis_m) / 1000.0, 2) if vis_m is not None else None,
            "humidityPct": round(float(hum), 0) if hum is not None else None,
            "windSpeedKmh": round(float(wind), 1) if wind is not None else None,
        }

    all_times = sorted(set(weather_by_time.keys()) | set(pm25_by_time.keys()))
    merged: list[dict[str, Any]] = []
    for ts in all_times:
        w = weather_by_time.get(ts) or {}
        merged.append(
            {
                "time": ts,
                "visibilityKm": w.get("visibilityKm"),
                "humidityPct": w.get("humidityPct"),
                "windSpeedKmh": w.get("windSpeedKmh"),
                "pm25": pm25_by_time.get(ts),
            }
        )
    return merged
