"""AWS Lambda handler for Winter Window API routes, corridor scoring, board cache, and SNS alerts."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
import time
from typing import Any

from alerts import AlertService, MAX_CITY_NAME_LENGTH
from cache import ForecastCache
from open_meteo import (
    PRESET_CITIES,
    SOURCE_METADATA,
    UpstreamError,
    fetch_merged_hourly,
    resolve_indian_city,
    search_indian_cities,
)
from openaq import fetch_nearest_ground_pm25, haversine_km
from scoring import FORMULA_SPEC, IST, rank_corridor_route, rank_next_12_hours

CACHE_TTL_SECONDS = int(os.environ.get("CACHE_TTL_SECONDS", "1800"))
_DEFAULT_CACHE = ForecastCache(ttl_seconds=CACHE_TTL_SECONDS)
_DEFAULT_ALERTS = AlertService()

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}


def _json_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body),
    }


def _log_structured(**fields: Any) -> None:
    print(json.dumps({"service": "winter-window", **fields}))


def _parse_bool_flag(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes"}


def _parse_demo_flags(raw_demo: str | None) -> tuple[bool, bool]:
    tokens = {tok.strip().lower() for tok in str(raw_demo or "").split(",") if tok.strip()}
    return ("missing" in tokens or "1" in tokens, "divergence" in tokens)


def _fetch_city_raw_bundle(location: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any] | None, float]:
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        om_future = pool.submit(fetch_merged_hourly, location["latitude"], location["longitude"])
        oaq_future = pool.submit(fetch_nearest_ground_pm25, location["latitude"], location["longitude"])
        raw_hours = om_future.result()
        ground_station = oaq_future.result()
    return raw_hours, ground_station, round((time.perf_counter() - t0) * 1000, 1)


def _build_forecast_payload(
    location: dict[str, Any],
    cache: ForecastCache,
    demo_missing: bool = False,
    demo_divergence: bool = False,
    force_refresh: bool = False,
    now_ist: datetime | None = None,
) -> tuple[dict[str, Any], float]:
    cache_key = cache.build_key(location["latitude"], location["longitude"])
    if demo_missing or demo_divergence:
        suffix = f"m{int(demo_missing)}d{int(demo_divergence)}"
        cache_key = f"{cache_key}#demo_{suffix}"

    if not force_refresh:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached, 0.0

    raw_hours, ground_station, upstream_ms = _fetch_city_raw_bundle(location)
    ranked = rank_next_12_hours(
        raw_hours,
        now_ist=now_ist,
        demo_missing=demo_missing,
        ground_station=ground_station,
        demo_divergence=demo_divergence,
    )
    fetched_at = (now_ist or datetime.now(IST)).astimezone(IST).isoformat(timespec="seconds")

    payload: dict[str, Any] = {
        "mode": "single",
        "location": {
            "name": location["name"],
            "admin1": location.get("admin1", ""),
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "countryCode": location.get("countryCode", "IN"),
            "timezone": "Asia/Kolkata",
        },
        "fetchedAt": fetched_at,
        "formula": FORMULA_SPEC,
        "sources": SOURCE_METADATA,
        **ranked,
    }
    stored = cache.put(cache_key, payload)
    return stored, upstream_ms


def _build_corridor_payload(
    origin: dict[str, Any],
    destination: dict[str, Any],
    travel_hours: int,
    cache: ForecastCache,
    demo_missing: bool = False,
    demo_divergence: bool = False,
    force_refresh: bool = False,
    now_ist: datetime | None = None,
) -> tuple[dict[str, Any], float]:
    orig_key = cache.build_key(origin["latitude"], origin["longitude"]).replace("coord#", "")
    dest_key = cache.build_key(destination["latitude"], destination["longitude"]).replace("coord#", "")
    cache_key = f"route#{orig_key}_to_{dest_key}#h{travel_hours}"
    if demo_missing or demo_divergence:
        cache_key = f"{cache_key}#demo_m{int(demo_missing)}d{int(demo_divergence)}"

    if not force_refresh:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached, 0.0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        orig_future = pool.submit(_fetch_city_raw_bundle, origin)
        dest_future = pool.submit(_fetch_city_raw_bundle, destination)
        orig_hours, orig_station, _ = orig_future.result()
        dest_hours, dest_station, _ = dest_future.result()
    upstream_ms = round((time.perf_counter() - t0) * 1000, 1)

    distance_km = haversine_km(
        origin["latitude"],
        origin["longitude"],
        destination["latitude"],
        destination["longitude"],
    )
    ranked = rank_corridor_route(
        orig_hours,
        dest_hours,
        origin_name=origin["name"],
        dest_name=destination["name"],
        travel_hours=travel_hours,
        distance_km=distance_km,
        now_ist=now_ist,
        demo_missing=demo_missing,
        origin_station=orig_station,
        dest_station=dest_station,
        demo_divergence=demo_divergence,
    )
    fetched_at = (now_ist or datetime.now(IST)).astimezone(IST).isoformat(timespec="seconds")

    payload: dict[str, Any] = {
        "mode": "corridor",
        "location": {
            "name": f"{origin['name']} -> {destination['name']}",
            "admin1": f"+{travel_hours}h commute",
            "latitude": origin["latitude"],
            "longitude": origin["longitude"],
            "countryCode": "IN",
            "timezone": "Asia/Kolkata",
        },
        "destination": {
            "name": destination["name"],
            "admin1": destination.get("admin1", ""),
            "latitude": destination["latitude"],
            "longitude": destination["longitude"],
        },
        "fetchedAt": fetched_at,
        "formula": FORMULA_SPEC,
        "sources": SOURCE_METADATA,
        **ranked,
    }
    stored = cache.put(cache_key, payload)
    return stored, upstream_ms


def _compute_drift_note(prev_city: dict[str, Any] | None, best_label: str, best_score: int | None) -> str:
    if not prev_city:
        return "Baseline snapshot"
    prev_label = prev_city.get("bestWindowLabel")
    prev_score = prev_city.get("bestWindowScore")
    if prev_label and best_label and prev_label != best_label:
        return f"Window shifted from {prev_label} -> {best_label}"
    if isinstance(prev_score, int) and isinstance(best_score, int) and prev_score != best_score:
        diff = best_score - prev_score
        sign = f"+{diff}" if diff > 0 else str(diff)
        return f"Score changed {sign} pts"
    return "Steady since last check"


def _refresh_single_board_city(
    city: dict[str, Any],
    cache: ForecastCache,
    prev_by_name: dict[str, dict[str, Any]],
    force_refresh: bool = True,
) -> dict[str, Any]:
    payload, _ = _build_forecast_payload(city, cache=cache, force_refresh=force_refresh)
    verdict = payload["verdict"]
    best = verdict.get("bestWindow") or {}
    now_hour = next((h for h in payload["hours"] if h["status"] == "ok"), {})
    fog = payload.get("fogPersistence") or {}
    best_label = best.get("label", "—")
    best_score = best.get("windowScore")

    return {
        "name": city["name"],
        "admin1": city.get("admin1", ""),
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "verdictCode": verdict["code"],
        "actionLabel": verdict["actionLabel"],
        "bestWindowLabel": best_label,
        "bestWindowScore": best_score,
        "visibilityKm": now_hour.get("visibilityKm"),
        "pm25": now_hour.get("pm25"),
        "windSpeedKmh": fog.get("windSpeedKmh"),
        "humidityPct": fog.get("humidityPct"),
        "calibrationStatus": payload["calibration"]["status"],
        "driftNote": _compute_drift_note(prev_by_name.get(city["name"]), best_label, best_score),
    }


def _run_prewarm(
    cache: ForecastCache,
    alerts: AlertService,
    request_id: str,
    publish_summary_alert: bool = False,
    force_refresh: bool = True,
) -> dict[str, Any]:
    t_start = time.perf_counter()
    prev_board = cache.get_board() or {}
    prev_by_name = {item["name"]: item for item in prev_board.get("cities", []) if "name" in item}

    board_cities: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {}
        for idx, city in enumerate(PRESET_CITIES):
            if idx > 0 and idx % 2 == 0 and force_refresh:
                time.sleep(0.15)
            futures[
                pool.submit(_refresh_single_board_city, city, cache, prev_by_name, force_refresh)
            ] = city
        for future, city in futures.items():
            try:
                board_cities.append(future.result())
            except UpstreamError as exc:
                errors.append({"city": city["name"], "error": str(exc)})

    board_cities.sort(key=lambda c: (-(c.get("bestWindowScore") or 0), c["name"]))
    updated_at = datetime.now(IST).isoformat(timespec="seconds")
    board_payload = {
        "updatedAt": updated_at,
        "cities": board_cities,
        "errors": errors,
    }
    stored_board = cache.put_board(board_payload)

    alert_result = None
    severe_cities = [c for c in board_cities if (c.get("bestWindowScore") or 0) < 45]
    if publish_summary_alert and severe_cities:
        names = ", ".join(c["name"] for c in severe_cities[:5])
        alert_result = alerts.publish_alert(
            subject=f"Winter Window Alert: Poor 12h commute windows in {len(severe_cities)} cities",
            message=(
                f"EventBridge 30-minute check ({updated_at}) flagged severe fog/PM2.5 windows "
                f"(score < 45) across: {names}."
            ),
        )

    total_ms = round((time.perf_counter() - t_start) * 1000, 1)
    _log_structured(
        requestId=request_id,
        eventType="eventbridge_prewarm",
        refreshedCount=len(board_cities),
        errorCount=len(errors),
        severeCitiesCount=len(severe_cities),
        totalLatencyMs=total_ms,
        cacheBackend=cache.backend_name,
    )
    return {
        "status": "ok",
        "refreshed": [c["name"] for c in board_cities],
        "errors": errors,
        "board": stored_board,
        "alert": alert_result,
        "totalLatencyMs": total_ms,
    }


def _extract_http_parts(event: dict[str, Any]) -> tuple[str, str, dict[str, str], str]:
    request_ctx = event.get("requestContext") or {}
    http_info = request_ctx.get("http") or {}
    method = (http_info.get("method") or event.get("httpMethod") or "GET").upper()
    path = event.get("rawPath") or event.get("path") or "/"
    if path.startswith("/api/"):
        path = path[4:]
    elif path == "/api":
        path = "/"
    query = event.get("queryStringParameters") or {}
    body = event.get("body") or ""
    return method, path, {k: v for k, v in query.items() if v is not None}, body


def _parse_json_body(raw_body: str) -> dict[str, Any]:
    if not raw_body:
        return {}
    try:
        parsed = json.loads(raw_body)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def lambda_handler(
    event: dict[str, Any],
    context: Any = None,
    cache: ForecastCache | None = None,
    alerts: AlertService | None = None,
) -> dict[str, Any]:
    """Handle API Gateway HTTP events and EventBridge scheduled pre-warming."""
    active_cache = cache or _DEFAULT_CACHE
    active_alerts = alerts or _DEFAULT_ALERTS
    request_id = getattr(context, "aws_request_id", "local")

    if event.get("source") == "aws.events" or event.get("action") == "prewarm":
        return _run_prewarm(
            active_cache,
            active_alerts,
            request_id,
            publish_summary_alert=bool(event.get("publishAlert", True)),
        )

    t_start = time.perf_counter()
    method, path, query, raw_body = _extract_http_parts(event)

    if method == "OPTIONS":
        return _json_response(204, {})

    if path == "/health":
        return _json_response(
            200,
            {
                "status": "ok",
                "service": "winter-window",
                "cacheBackend": active_cache.backend_name,
                "snsConfigured": active_alerts.is_live_aws,
                "presetCitiesCount": len(PRESET_CITIES),
            },
        )

    if path == "/cities":
        q = query.get("q", "")
        try:
            cities = search_indian_cities(q)
            return _json_response(200, {"cities": cities, "presets": PRESET_CITIES})
        except UpstreamError as exc:
            return _json_response(502, {"error": "Could not reach city geocoding service.", "detail": str(exc)})

    if path == "/board":
        force_refresh = _parse_bool_flag(query.get("refresh"))
        board = None if force_refresh else active_cache.get_board()
        if board is None:
            prewarm_res = _run_prewarm(
                active_cache,
                active_alerts,
                request_id,
                publish_summary_alert=False,
                force_refresh=force_refresh,
            )
            board = prewarm_res["board"]
        total_ms = round((time.perf_counter() - t_start) * 1000, 1)
        _log_structured(
            requestId=request_id,
            route="/board",
            cacheHit=board["cache"]["hit"],
            citiesCount=len(board.get("cities", [])),
            totalLatencyMs=total_ms,
        )
        return _json_response(200, board)

    if path == "/alerts/subscribe" and method == "POST":
        payload = _parse_json_body(raw_body)
        try:
            result = active_alerts.subscribe_email(
                email=str(payload.get("email", "")),
                city=str(payload.get("city", "Delhi")),
                threshold_score=int(payload.get("threshold", 60)),
            )
            return _json_response(200, result)
        except ValueError as exc:
            return _json_response(400, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive AWS SDK error mapping
            return _json_response(502, {"error": "Could not register SNS subscription.", "detail": str(exc)})

    if path == "/alerts/test" and method == "POST":
        payload = _parse_json_body(raw_body)
        city_name = str(payload.get("city", "Delhi")).strip() or "Delhi"
        if len(city_name) > MAX_CITY_NAME_LENGTH:
            return _json_response(
                400,
                {"error": f"City name must be {MAX_CITY_NAME_LENGTH} characters or fewer."},
            )
        alert_res = active_alerts.publish_alert(
            subject=f"Winter Window Test Alert: {city_name}",
            message=f"Test fog & PM2.5 shift notification for {city_name} triggered via Winter Window API.",
        )
        return _json_response(200, alert_res)

    if path == "/forecast":
        city_param = (query.get("city") or "").strip()
        dest_city_param = (query.get("destCity") or "").strip()
        lat_param = query.get("lat")
        lon_param = query.get("lon")
        name_param = (query.get("name") or city_param or "Selected city").strip()
        demo_missing, demo_divergence = _parse_demo_flags(query.get("demo"))
        force_refresh = _parse_bool_flag(query.get("refresh"))

        try:
            travel_hours = max(0, min(6, int(query.get("travelHours", "1"))))
        except ValueError:
            travel_hours = 1

        try:
            if lat_param is not None and lon_param is not None:
                try:
                    lat = float(lat_param)
                    lon = float(lon_param)
                except ValueError:
                    return _json_response(400, {"error": "Invalid lat/lon query parameters."})
                location = {
                    "name": name_param,
                    "admin1": query.get("admin1", ""),
                    "latitude": round(lat, 5),
                    "longitude": round(lon, 5),
                    "countryCode": "IN",
                }
            elif city_param:
                location = resolve_indian_city(city_param)
                if location is None:
                    return _json_response(
                        404,
                        {"error": f'No Indian city matched "{city_param}". Try a city like Delhi or Lucknow.'},
                    )
            else:
                return _json_response(400, {"error": "Provide ?city=<name> or ?lat=<lat>&lon=<lon>."})

            if dest_city_param:
                destination = resolve_indian_city(dest_city_param)
                if destination is None:
                    return _json_response(
                        404,
                        {"error": f'No Indian destination matched "{dest_city_param}".'},
                    )
                payload, upstream_ms = _build_corridor_payload(
                    location,
                    destination,
                    travel_hours=travel_hours,
                    cache=active_cache,
                    demo_missing=demo_missing,
                    demo_divergence=demo_divergence,
                    force_refresh=force_refresh,
                )
            else:
                payload, upstream_ms = _build_forecast_payload(
                    location,
                    cache=active_cache,
                    demo_missing=demo_missing,
                    demo_divergence=demo_divergence,
                    force_refresh=force_refresh,
                )

            total_ms = round((time.perf_counter() - t_start) * 1000, 1)
            _log_structured(
                requestId=request_id,
                route="/forecast",
                mode=payload["mode"],
                city=payload["location"]["name"],
                cacheHit=payload["cache"]["hit"],
                cacheBackend=payload["cache"]["backend"],
                calibrationStatus=payload["calibration"]["status"],
                upstreamLatencyMs=upstream_ms,
                totalLatencyMs=total_ms,
                excludedHours=payload["summary"]["excludedHours"],
                verdictCode=payload["verdict"]["code"],
            )
            return _json_response(200, payload)
        except UpstreamError as exc:
            total_ms = round((time.perf_counter() - t_start) * 1000, 1)
            _log_structured(
                requestId=request_id,
                route="/forecast",
                city=name_param,
                error=str(exc),
                totalLatencyMs=total_ms,
            )
            return _json_response(
                502,
                {"error": "Forecast upstream service is temporarily unavailable. Please retry.", "detail": str(exc)},
            )

    return _json_response(404, {"error": f"Unknown route: {path}"})
