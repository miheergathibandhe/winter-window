"""OpenAQ v3 client for nearest Indian ground-station PM2.5 calibration."""

from __future__ import annotations

import json
import math
import os
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OPENAQ_LOCATIONS_URL = "https://api.openaq.org/v3/locations"
OPENAQ_MAX_READING_AGE = timedelta(hours=2)


def _parse_utc_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in km between two WGS84 points."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def _openaq_get(url: str, api_key: str, timeout: float = 4.0) -> dict[str, Any]:
    req = Request(
        url,
        headers={
            "X-API-Key": api_key,
            "Accept": "application/json",
            "User-Agent": "WinterWindow/2.0",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_nearest_ground_pm25(
    latitude: float,
    longitude: float,
    api_key: str | None = None,
    radius_meters: int = 25000,
) -> dict[str, Any] | None:
    """Fetch nearest live PM2.5 station reading from OpenAQ v3 when API key is configured."""
    key = (api_key or os.environ.get("OPENAQ_API_KEY", "")).strip()
    if not key:
        return None

    query = urlencode(
        {
            "coordinates": f"{latitude},{longitude}",
            "radius": radius_meters,
            "parameters_id": 2,
            "limit": 5,
        }
    )
    try:
        loc_payload = _openaq_get(f"{OPENAQ_LOCATIONS_URL}?{query}", key)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return None

    candidates = []
    for loc in loc_payload.get("results") or []:
        coords = loc.get("coordinates") or {}
        if coords.get("latitude") is None or coords.get("longitude") is None:
            continue
        sensors = loc.get("sensors") or []
        pm25_sensor_ids = {
            s.get("id")
            for s in sensors
            if (s.get("parameter") or {}).get("id") == 2 or (s.get("parameter") or {}).get("name") == "pm25"
        }
        if not pm25_sensor_ids:
            continue
        dist = haversine_km(latitude, longitude, float(coords["latitude"]), float(coords["longitude"]))
        candidates.append((dist, loc, pm25_sensor_ids))

    candidates.sort(key=lambda item: item[0])

    for dist_km, loc, pm25_sensor_ids in candidates[:3]:
        loc_id = loc.get("id")
        if not loc_id:
            continue
        try:
            latest_payload = _openaq_get(f"{OPENAQ_LOCATIONS_URL}/{loc_id}/latest", key)
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
            continue

        for reading in latest_payload.get("results") or []:
            sensor_id = reading.get("sensorsId")
            value = reading.get("value")
            if sensor_id in pm25_sensor_ids and isinstance(value, (int, float)) and value >= 0:
                dt = reading.get("datetime") or {}
                measured_at = _parse_utc_timestamp(dt.get("utc") or dt.get("local"))
                if measured_at is None:
                    continue
                age = datetime.now(timezone.utc) - measured_at
                if age < timedelta(0) or age > OPENAQ_MAX_READING_AGE:
                    continue
                provider = (loc.get("provider") or {}).get("name") or "OpenAQ"
                return {
                    "stationId": loc_id,
                    "stationName": loc.get("name") or loc.get("locality") or "Ground Station",
                    "provider": provider,
                    "distanceKm": dist_km,
                    "pm25": round(float(value), 1),
                    "measuredAt": dt.get("local") or dt.get("utc") or "",
                }

    return None
