"""Deterministic visibility + PM2.5 scoring, OpenAQ ground bias calibration, and time-shifted corridor ranking."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))

SCORE_MATRIX: dict[tuple[str, str], int] = {
    ("good", "good"): 100,
    ("good", "cautious"): 80,
    ("cautious", "good"): 80,
    ("cautious", "cautious"): 65,
    ("good", "bad"): 55,
    ("bad", "good"): 50,
    ("cautious", "bad"): 40,
    ("bad", "cautious"): 40,
    ("bad", "bad"): 20,
}

FORMULA_SPEC: dict[str, Any] = {
    "visibilityKm": {
        "good": "> 5.0 km",
        "cautious": "1.0 - 5.0 km",
        "bad": "< 1.0 km",
    },
    "pm25UgM3": {
        "good": "< 60 ug/m3",
        "cautious": "60 - 100 ug/m3",
        "bad": "> 100 ug/m3",
    },
    "windowRule": (
        "Each consecutive 2-hour slot is scored by min(hour1, hour2) so one bad hour "
        "cannot hide behind a good neighbor; ties break by higher average score, "
        "lower PM2.5, higher visibility, then earliest hour."
    ),
    "corridorRule": (
        "In route mode, each departure hour T at Origin is paired with arrival hour T + travelHours "
        "at Destination using min(originScore, destScore)."
    ),
    "calibrationRule": (
        "When an OpenAQ ground PM2.5 station is available, hours are anchored by "
        "ground/model ratio decaying exponentially (0.72^h) back to the forecast curve."
    ),
    "missingRule": "Any hour missing visibility or PM2.5 is excluded, never replaced with 0.",
    "matrix": {
        vis_band: {
            pm_band: SCORE_MATRIX[(vis_band, pm_band)]
            for pm_band in ("good", "cautious", "bad")
        }
        for vis_band in ("good", "cautious", "bad")
    },
}

FORECAST_DISCLAIMER = (
    "Modeled hourly forecast guidance (optionally anchored to nearest OpenAQ station) — "
    "not a real-time road sensor or health/safety guarantee."
)


def _is_valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def classify_visibility(visibility_km: float) -> str:
    """Classify visibility distance in km into good, cautious, or bad."""
    if visibility_km < 1.0:
        return "bad"
    if visibility_km <= 5.0:
        return "cautious"
    return "good"


def classify_pm25(pm25: float) -> str:
    """Classify PM2.5 concentration (ug/m3) into good, cautious, or bad."""
    if pm25 < 60.0:
        return "good"
    if pm25 <= 100.0:
        return "cautious"
    return "bad"


def score_hour(visibility_km: float | None, pm25: float | None) -> dict[str, Any]:
    """Score a single hour or mark it missing when either metric is unavailable."""
    if not (_is_valid_number(visibility_km) and _is_valid_number(pm25)):
        return {
            "status": "missing",
            "visibilityKm": round(float(visibility_km), 2) if _is_valid_number(visibility_km) else None,
            "pm25": round(float(pm25), 1) if _is_valid_number(pm25) else None,
            "visibilityBand": classify_visibility(float(visibility_km)) if _is_valid_number(visibility_km) else "missing",
            "pm25Band": classify_pm25(float(pm25)) if _is_valid_number(pm25) else "missing",
            "score": None,
            "note": "Excluded: missing visibility or PM2.5 forecast",
        }

    vis = round(max(0.0, float(visibility_km)), 2)
    pm = round(max(0.0, float(pm25)), 1)
    vis_band = classify_visibility(vis)
    pm_band = classify_pm25(pm)
    score = SCORE_MATRIX[(vis_band, pm_band)]

    return {
        "status": "ok",
        "visibilityKm": vis,
        "pm25": pm,
        "visibilityBand": vis_band,
        "pm25Band": pm_band,
        "score": score,
        "note": f"Visibility {vis_band} ({vis:.1f} km), PM2.5 {pm_band} ({pm:.0f} µg/m³)",
    }


def _parse_ist_hour(time_str: str) -> datetime:
    dt = datetime.fromisoformat(time_str)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def _format_window_label(h1: dict[str, Any], h2: dict[str, Any]) -> str:
    end_dt = _parse_ist_hour(h2["time"]) + timedelta(hours=1)
    return f"{h1['hourLabel']} - {end_dt.strftime('%H:%M')}"


def _build_window(idx: int, h1: dict[str, Any], h2: dict[str, Any]) -> dict[str, Any]:
    return {
        "startIndex": idx,
        "endIndex": idx + 1,
        "startTime": h1["time"],
        "startLabel": h1["hourLabel"],
        "label": _format_window_label(h1, h2),
        "windowScore": min(h1["score"], h2["score"]),
        "avgScore": round((h1["score"] + h2["score"]) / 2.0, 1),
        "avgPm25": round((h1["pm25"] + h2["pm25"]) / 2.0, 1),
        "avgVisibilityKm": round((h1["visibilityKm"] + h2["visibilityKm"]) / 2.0, 2),
        "minVisibilityKm": round(min(h1["visibilityKm"], h2["visibilityKm"]), 2),
        "maxPm25": round(max(h1["pm25"], h2["pm25"]), 1),
    }


def _window_sort_key(window: dict[str, Any]) -> tuple[Any, ...]:
    return (
        -window["windowScore"],
        -window["avgScore"],
        window["avgPm25"],
        -window["avgVisibilityKm"],
        window["startIndex"],
    )


def compute_fog_persistence(hours: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize fog persistence risk from surface wind speed and relative humidity."""
    first_valid = next(
        (h for h in hours if _is_valid_number(h.get("windSpeedKmh")) and _is_valid_number(h.get("humidityPct"))),
        None,
    )
    if not first_valid:
        return {
            "level": "unknown",
            "windSpeedKmh": None,
            "humidityPct": None,
            "summary": "Surface wind and humidity context unavailable.",
        }

    wind = float(first_valid["windSpeedKmh"])
    hum = float(first_valid["humidityPct"])

    if hum >= 85 and wind <= 7.0:
        return {
            "level": "high",
            "windSpeedKmh": wind,
            "humidityPct": hum,
            "summary": f"Calm {wind:.1f} km/h wind and {hum:.0f}% RH trap surface mist",
        }
    if wind >= 12.0:
        return {
            "level": "low",
            "windSpeedKmh": wind,
            "humidityPct": hum,
            "summary": f"Dispersing {wind:.1f} km/h breeze ({hum:.0f}% RH) clears fog faster",
        }
    return {
        "level": "moderate",
        "windSpeedKmh": wind,
        "humidityPct": hum,
        "summary": f"Moderate dispersion ({wind:.1f} km/h wind, {hum:.0f}% RH)",
    }


def slice_upcoming_hours(
    hourly_records: list[dict[str, Any]],
    now_ist: datetime | None = None,
    count: int = 12,
) -> tuple[datetime, list[dict[str, Any]]]:
    """Filter raw hourly records starting from the current IST hour."""
    if now_ist is None:
        now_ist = datetime.now(IST)
    elif now_ist.tzinfo is None:
        now_ist = now_ist.replace(tzinfo=IST)
    else:
        now_ist = now_ist.astimezone(IST)

    current_hour_floor = now_ist.replace(minute=0, second=0, microsecond=0)
    upcoming: list[dict[str, Any]] = []
    for item in sorted(hourly_records, key=lambda row: row["time"]):
        dt = _parse_ist_hour(item["time"])
        if dt >= current_hour_floor:
            upcoming.append(
                {
                    "time": dt.strftime("%Y-%m-%dT%H:%M"),
                    "hourLabel": dt.strftime("%H:%M"),
                    "visibilityKm": item.get("visibilityKm"),
                    "pm25": item.get("pm25"),
                    "modelPm25": item.get("pm25"),
                    "humidityPct": item.get("humidityPct"),
                    "windSpeedKmh": item.get("windSpeedKmh"),
                }
            )
        if len(upcoming) == count:
            break
    return current_hour_floor, upcoming


def apply_ground_calibration(
    upcoming: list[dict[str, Any]],
    ground_station: dict[str, Any] | None = None,
    demo_divergence: bool = False,
) -> dict[str, Any]:
    """Anchor CAMS PM2.5 curve against nearest live OpenAQ station (or simulated divergence demo)."""
    model_now = next((row["modelPm25"] for row in upcoming if _is_valid_number(row.get("modelPm25"))), None)

    active_station = ground_station
    status = "anchored_live"
    if demo_divergence and _is_valid_number(model_now):
        simulated_ground = round(max(155.0, float(model_now) * 2.1), 1)
        active_station = {
            "stationName": "Demo Ground Sensor (Simulated Divergence)",
            "provider": "CPCB / OpenAQ Demo",
            "distanceKm": 2.4,
            "pm25": simulated_ground,
            "measuredAt": upcoming[0]["time"] if upcoming else "",
        }
        status = "demo_simulated"

    if not active_station or not _is_valid_number(model_now):
        return {
            "status": "unanchored",
            "applied": False,
            "stationName": None,
            "provider": None,
            "distanceKm": None,
            "measuredAt": None,
            "modelPm25Now": round(float(model_now), 1) if _is_valid_number(model_now) else None,
            "groundPm25Now": None,
            "divergenceRatio": 1.0,
            "note": "Global ~45 km CAMS forecast (not anchored to a street sensor)",
        }

    ground_val = float(active_station["pm25"])
    model_val = max(1.0, float(model_now))
    ratio = round(min(3.0, max(0.5, ground_val / model_val)), 2)

    for idx, row in enumerate(upcoming):
        raw_pm = row.get("modelPm25")
        if _is_valid_number(raw_pm):
            decay_factor = 1.0 + (ratio - 1.0) * (0.72 ** idx)
            row["pm25"] = round(max(0.0, float(raw_pm) * decay_factor), 1)

    pct_diff = round((ratio - 1.0) * 100)
    direction = f"+{pct_diff}%" if pct_diff >= 0 else f"{pct_diff}%"

    return {
        "status": status,
        "applied": True,
        "stationName": active_station.get("stationName"),
        "provider": active_station.get("provider"),
        "distanceKm": active_station.get("distanceKm"),
        "measuredAt": active_station.get("measuredAt"),
        "modelPm25Now": round(float(model_now), 1),
        "groundPm25Now": round(ground_val, 1),
        "divergenceRatio": ratio,
        "note": (
            f"Ground station reads {ground_val:.0f} ug/m3 vs CAMS model {float(model_now):.0f} ug/m3 "
            f"({direction}). Forecast anchored near-term with 0.72^h decay."
        ),
    }


def _build_verdict(
    now_window: dict[str, Any] | None,
    best_window: dict[str, Any] | None,
    excluded_count: int,
    context_label: str = "",
) -> dict[str, Any]:
    if best_window is None:
        return {
            "code": "insufficient_data",
            "actionLabel": "Data incomplete",
            "headline": "Not enough consecutive forecast hours",
            "reason": (
                f"{excluded_count} of the next 12 hours have missing visibility or PM2.5 data, "
                "so no consecutive 2-hour window could be scored."
            ),
            "bestWindow": None,
            "nowWindow": now_window,
            "disclaimer": FORECAST_DISCLAIMER,
        }

    excluded_suffix = (
        f" ({excluded_count} slot{'s' if excluded_count != 1 else ''} excluded due to missing data.)"
        if excluded_count > 0
        else ""
    )
    prefix = f"{context_label} " if context_label else ""

    if best_window["windowScore"] < 60:
        if now_window and now_window["startIndex"] != best_window["startIndex"]:
            compare_text = (
                f"Right now ({now_window['label']}) averages {now_window['avgVisibilityKm']:.1f} km visibility "
                f"and {now_window['avgPm25']:.0f} µg/m³ PM2.5; {best_window['label']} eases slightly to "
                f"{best_window['avgVisibilityKm']:.1f} km and {best_window['avgPm25']:.0f} µg/m³."
            )
        else:
            compare_text = (
                f"Least-bad slot is {best_window['label']} with {best_window['avgVisibilityKm']:.1f} km "
                f"visibility and {best_window['avgPm25']:.0f} µg/m³ PM2.5."
            )
        return {
            "code": "no_clean_window",
            "actionLabel": "No clean window",
            "headline": f"Poor conditions all 12h — least-bad: {best_window['label']}",
            "reason": (
                f"{prefix}Every 2-hour slot has at least one poor metric (<1 km visibility or >100 µg/m³ PM2.5). "
                f"{compare_text}{excluded_suffix}"
            ),
            "bestWindow": best_window,
            "nowWindow": now_window,
            "disclaimer": FORECAST_DISCLAIMER,
        }

    now_is_comparable = (
        now_window is not None
        and now_window["windowScore"] >= 60
        and (
            now_window["startIndex"] == best_window["startIndex"]
            or (
                best_window["windowScore"] - now_window["windowScore"] <= 5
                and best_window["avgScore"] - now_window["avgScore"] <= 5
            )
        )
    )

    if now_is_comparable and now_window is not None:
        return {
            "code": "leave_now",
            "actionLabel": "Leave now",
            "headline": f"Leave now ({now_window['label']})",
            "reason": (
                f"{prefix}The current 2-hour slot scores {now_window['windowScore']}/100 with "
                f"{now_window['avgVisibilityKm']:.1f} km avg visibility and {now_window['avgPm25']:.0f} µg/m³ "
                f"avg PM2.5 — matching the cleanest window in the next 12 hours.{excluded_suffix}"
            ),
            "bestWindow": now_window,
            "nowWindow": now_window,
            "disclaimer": FORECAST_DISCLAIMER,
        }

    if now_window is not None:
        compare_text = (
            f"Waiting shifts visibility from {now_window['avgVisibilityKm']:.1f} km to "
            f"{best_window['avgVisibilityKm']:.1f} km and PM2.5 from {now_window['avgPm25']:.0f} "
            f"to {best_window['avgPm25']:.0f} µg/m³ (window score {now_window['windowScore']} -> "
            f"{best_window['windowScore']})."
        )
    else:
        compare_text = (
            f"Current slot lacks complete data; {best_window['label']} scores {best_window['windowScore']}/100 "
            f"with {best_window['avgVisibilityKm']:.1f} km avg visibility and {best_window['avgPm25']:.0f} µg/m³ PM2.5."
        )

    return {
        "code": "wait",
        "actionLabel": f"Wait until {best_window['startLabel']}",
        "headline": f"Wait for {best_window['label']}",
        "reason": f"{prefix}{compare_text}{excluded_suffix}",
        "bestWindow": best_window,
        "nowWindow": now_window,
        "disclaimer": FORECAST_DISCLAIMER,
    }


def rank_next_12_hours(
    hourly_records: list[dict[str, Any]],
    now_ist: datetime | None = None,
    demo_missing: bool = False,
    ground_station: dict[str, Any] | None = None,
    demo_divergence: bool = False,
) -> dict[str, Any]:
    """Slice next 12 IST hours, apply ground calibration, score hours, and rank 2h windows."""
    current_hour_floor, upcoming = slice_upcoming_hours(hourly_records, now_ist=now_ist, count=12)
    calibration = apply_ground_calibration(
        upcoming,
        ground_station=ground_station,
        demo_divergence=demo_divergence,
    )

    if demo_missing and len(upcoming) >= 8:
        upcoming[2]["visibilityKm"] = None
        upcoming[7]["pm25"] = None

    scored_hours: list[dict[str, Any]] = []
    for idx, item in enumerate(upcoming):
        scored = score_hour(item.get("visibilityKm"), item.get("pm25"))
        scored_hours.append(
            {
                "index": idx,
                "time": item["time"],
                "hourLabel": item["hourLabel"],
                "modelPm25": round(float(item["modelPm25"]), 1) if _is_valid_number(item.get("modelPm25")) else None,
                "humidityPct": item.get("humidityPct"),
                "windSpeedKmh": item.get("windSpeedKmh"),
                "isBestWindow": False,
                **scored,
            }
        )

    windows: list[dict[str, Any]] = []
    for idx in range(len(scored_hours) - 1):
        h1, h2 = scored_hours[idx], scored_hours[idx + 1]
        if h1["status"] == "ok" and h2["status"] == "ok":
            windows.append(_build_window(idx, h1, h2))

    now_window = next((w for w in windows if w["startIndex"] == 0), None)
    best_window = min(windows, key=_window_sort_key) if windows else None

    valid_count = sum(1 for h in scored_hours if h["status"] == "ok")
    excluded_count = len(scored_hours) - valid_count
    verdict = _build_verdict(now_window, best_window, excluded_count)

    highlight = verdict.get("bestWindow") or best_window
    if highlight is not None:
        scored_hours[highlight["startIndex"]]["isBestWindow"] = True
        scored_hours[highlight["endIndex"]]["isBestWindow"] = True

    return {
        "windowStartIst": current_hour_floor.isoformat(),
        "hours": scored_hours,
        "rankedWindows": sorted(windows, key=_window_sort_key)[:5],
        "verdict": verdict,
        "calibration": calibration,
        "fogPersistence": compute_fog_persistence(scored_hours),
        "summary": {
            "totalHours": len(scored_hours),
            "validHours": valid_count,
            "excludedHours": excluded_count,
            "demoMissingApplied": bool(demo_missing),
            "demoDivergenceApplied": bool(demo_divergence),
        },
    }


def rank_corridor_route(
    origin_hourly: list[dict[str, Any]],
    dest_hourly: list[dict[str, Any]],
    origin_name: str,
    dest_name: str,
    travel_hours: int = 1,
    distance_km: float | None = None,
    now_ist: datetime | None = None,
    demo_missing: bool = False,
    origin_station: dict[str, Any] | None = None,
    dest_station: dict[str, Any] | None = None,
    demo_divergence: bool = False,
) -> dict[str, Any]:
    """Score time-shifted Origin@T -> Destination@(T+travel_hours) commute corridors."""
    travel_hours = max(0, min(6, int(travel_hours)))
    current_hour_floor, origin_up = slice_upcoming_hours(origin_hourly, now_ist=now_ist, count=12)
    _, dest_up = slice_upcoming_hours(dest_hourly, now_ist=now_ist, count=12 + travel_hours)

    origin_cal = apply_ground_calibration(origin_up, origin_station, demo_divergence=demo_divergence)
    dest_cal = apply_ground_calibration(dest_up, dest_station, demo_divergence=demo_divergence)

    if demo_missing and len(origin_up) >= 8:
        origin_up[2]["visibilityKm"] = None
        if len(dest_up) > 7 + travel_hours:
            dest_up[7 + travel_hours]["pm25"] = None

    corridor_hours: list[dict[str, Any]] = []
    for idx, orig_row in enumerate(origin_up):
        dest_idx = idx + travel_hours
        dest_row = dest_up[dest_idx] if dest_idx < len(dest_up) else None

        orig_scored = score_hour(orig_row.get("visibilityKm"), orig_row.get("pm25"))
        dest_scored = (
            score_hour(dest_row.get("visibilityKm"), dest_row.get("pm25"))
            if dest_row is not None
            else {"status": "missing", "score": None, "visibilityKm": None, "pm25": None}
        )

        if orig_scored["status"] == "ok" and dest_scored["status"] == "ok":
            bottleneck_score = min(orig_scored["score"], dest_scored["score"])
            worst_vis = min(orig_scored["visibilityKm"], dest_scored["visibilityKm"])
            worst_pm = max(orig_scored["pm25"], dest_scored["pm25"])
            limiting_leg = origin_name if orig_scored["score"] <= dest_scored["score"] else dest_name
            corridor_hours.append(
                {
                    "index": idx,
                    "time": orig_row["time"],
                    "hourLabel": orig_row["hourLabel"],
                    "arrivalHourLabel": dest_row["hourLabel"],
                    "status": "ok",
                    "score": bottleneck_score,
                    "visibilityKm": worst_vis,
                    "pm25": worst_pm,
                    "modelPm25": orig_row.get("modelPm25"),
                    "visibilityBand": classify_visibility(worst_vis),
                    "pm25Band": classify_pm25(worst_pm),
                    "humidityPct": orig_row.get("humidityPct"),
                    "windSpeedKmh": orig_row.get("windSpeedKmh"),
                    "origin": orig_scored,
                    "destination": dest_scored,
                    "limitingLeg": limiting_leg,
                    "isBestWindow": False,
                    "note": (
                        f"Depart {origin_name} {orig_row['hourLabel']} ({orig_scored['score']}) -> "
                        f"Arrive {dest_name} {dest_row['hourLabel']} ({dest_scored['score']}); "
                        f"bottleneck: {limiting_leg}"
                    ),
                }
            )
        else:
            corridor_hours.append(
                {
                    "index": idx,
                    "time": orig_row["time"],
                    "hourLabel": orig_row["hourLabel"],
                    "arrivalHourLabel": dest_row["hourLabel"] if dest_row else "—",
                    "status": "missing",
                    "score": None,
                    "visibilityKm": orig_scored.get("visibilityKm"),
                    "pm25": orig_scored.get("pm25"),
                    "modelPm25": orig_row.get("modelPm25"),
                    "visibilityBand": orig_scored.get("visibilityBand", "missing"),
                    "pm25Band": orig_scored.get("pm25Band", "missing"),
                    "humidityPct": orig_row.get("humidityPct"),
                    "windSpeedKmh": orig_row.get("windSpeedKmh"),
                    "origin": orig_scored,
                    "destination": dest_scored,
                    "limitingLeg": "missing",
                    "isBestWindow": False,
                    "note": "Excluded: missing departure or arrival forecast",
                }
            )

    windows: list[dict[str, Any]] = []
    for idx in range(len(corridor_hours) - 1):
        h1, h2 = corridor_hours[idx], corridor_hours[idx + 1]
        if h1["status"] == "ok" and h2["status"] == "ok":
            windows.append(_build_window(idx, h1, h2))

    now_window = next((w for w in windows if w["startIndex"] == 0), None)
    best_window = min(windows, key=_window_sort_key) if windows else None

    valid_count = sum(1 for h in corridor_hours if h["status"] == "ok")
    excluded_count = len(corridor_hours) - valid_count
    verdict = _build_verdict(
        now_window,
        best_window,
        excluded_count,
        context_label=f"Route {origin_name} -> {dest_name} (+{travel_hours}h travel):",
    )

    highlight = verdict.get("bestWindow") or best_window
    if highlight is not None:
        corridor_hours[highlight["startIndex"]]["isBestWindow"] = True
        corridor_hours[highlight["endIndex"]]["isBestWindow"] = True

    grid_note = None
    if distance_km is not None and distance_km < 35.0:
        grid_note = (
            f"{origin_name} and {dest_name} are {distance_km:.1f} km apart; India CAMS air quality uses "
            "an ~45 km global grid, so regional PM2.5 may overlap while arrival-time shift & weather still vary."
        )

    return {
        "windowStartIst": current_hour_floor.isoformat(),
        "hours": corridor_hours,
        "rankedWindows": sorted(windows, key=_window_sort_key)[:5],
        "verdict": verdict,
        "calibration": origin_cal,
        "destinationCalibration": dest_cal,
        "fogPersistence": compute_fog_persistence(corridor_hours),
        "routeInfo": {
            "originName": origin_name,
            "destinationName": dest_name,
            "travelHours": travel_hours,
            "distanceKm": distance_km,
            "gridNote": grid_note,
        },
        "summary": {
            "totalHours": len(corridor_hours),
            "validHours": valid_count,
            "excludedHours": excluded_count,
            "demoMissingApplied": bool(demo_missing),
            "demoDivergenceApplied": bool(demo_divergence),
        },
    }
