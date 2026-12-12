"""Tools the agent can call: JSON schemas for the model plus the Python functions behind them."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

from mission_control import orbit, weather
from mission_control.tles import SatelliteNotFound, TLEUnavailable, load_satellite

MAX_DAYS = 10
MAX_FORECAST_TIMES = 12
MAX_PASSES_RETURNED = 12  # keeps tool output small for free-tier token limits


def geocode_place(place: str) -> dict:
    return weather.geocode(place)


def get_current_position(satellite: str) -> dict:
    sat, info = load_satellite(satellite)
    return {**info, **orbit.current_position(sat)}


def get_satellite_passes(
    satellite: str,
    latitude: float,
    longitude: float,
    timezone_name: str = "UTC",
    days: float = 3,
    min_elevation_deg: float = 10.0,
    start_utc: str | None = None,
) -> dict:
    latitude, longitude = float(latitude), float(longitude)  # small models sometimes send numbers as strings
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Latitude must be in [-90, 90] and longitude in [-180, 180].")
    days = max(0.5, min(float(days), MAX_DAYS))
    min_elevation_deg = max(0.0, min(float(min_elevation_deg), 80.0))
    try:
        ZoneInfo(timezone_name)
    except Exception as exc:  # unknown IANA zone
        raise ValueError(f"Unknown timezone '{timezone_name}'. Use an IANA name like 'Asia/Kolkata'.") from exc

    start = datetime.now(timezone.utc)
    if start_utc:
        start = datetime.fromisoformat(start_utc.replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)

    sat, info = load_satellite(satellite)
    passes = orbit.find_passes(sat, latitude, longitude, start, days, min_elevation_deg, timezone_name)
    return {
        **info,
        "window_start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days_searched": days,
        "min_elevation_deg": min_elevation_deg,
        "pass_count": len(passes),
        "visible_pass_count": sum(p["visibility"] == "visible_to_naked_eye" for p in passes),
        "passes_truncated": len(passes) > MAX_PASSES_RETURNED,
        "passes": passes[:MAX_PASSES_RETURNED],
    }


def get_cloud_forecast(latitude: float, longitude: float, times_utc: list[str]) -> dict:
    if not times_utc:
        raise ValueError("Provide at least one time.")
    forecasts = weather.cloud_forecast(float(latitude), float(longitude), times_utc[:MAX_FORECAST_TIMES])
    return {"source": "open-meteo", "forecasts": forecasts}


TOOL_FUNCTIONS = {
    "geocode_place": geocode_place,
    "get_current_position": get_current_position,
    "get_satellite_passes": get_satellite_passes,
    "get_cloud_forecast": get_cloud_forecast,
}

TOOL_SCHEMAS = [
    {
        "name": "geocode_place",
        "description": (
            "Convert a place name (city, town, landmark) into latitude, longitude and IANA timezone. "
            "Call this first whenever the user mentions a location by name."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"place": {"type": "string", "description": "e.g. 'Prayagraj' or 'Paris, France'"}},
            "required": ["place"],
        },
    },
    {
        "name": "get_current_position",
        "description": (
            "Get where a satellite is right now: latitude, longitude, altitude (km) and speed (km/s) "
            "computed from the latest orbital elements."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "satellite": {"type": "string", "description": "Common name ('ISS', 'Hubble', 'Tiangong') or NORAD number"}
            },
            "required": ["satellite"],
        },
    },
    {
        "name": "get_satellite_passes",
        "description": (
            "Predict upcoming passes of a satellite over a ground location. Each pass has rise/peak/set times (UTC and local), "
            "directions, peak elevation, and a 'visibility' verdict: visible_to_naked_eye, daylight_sky_too_bright, "
            "or satellite_in_earth_shadow. Starts from the current time unless start_utc is given."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "satellite": {"type": "string", "description": "Common name or NORAD number"},
                "latitude": {"type": "number"},
                "longitude": {"type": "number"},
                "timezone_name": {"type": "string", "description": "IANA timezone for local times, e.g. 'Asia/Kolkata'. Default UTC."},
                "days": {"type": "number", "description": f"How many days ahead to search (max {MAX_DAYS}). Default 3."},
                "min_elevation_deg": {"type": "number", "description": "Ignore passes that never rise above this angle. Default 10."},
                "start_utc": {"type": "string", "description": "Optional ISO 8601 start time. Defaults to now."},
            },
            "required": ["satellite", "latitude", "longitude"],
        },
    },
    {
        "name": "get_cloud_forecast",
        "description": (
            "Get forecast cloud cover and rain probability for a location at specific UTC times "
            f"(up to {MAX_FORECAST_TIMES} times, within the next ~10 days). Use the peak_utc times from get_satellite_passes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "latitude": {"type": "number"},
                "longitude": {"type": "number"},
                "times_utc": {"type": "array", "items": {"type": "string"}, "description": "ISO 8601 UTC times"},
            },
            "required": ["latitude", "longitude", "times_utc"],
        },
    },
]


def run_tool(name: str, args: dict) -> dict:
    """Execute a tool and always return a JSON-serialisable dict (errors become {'error': ...})."""
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'."}
    try:
        return fn(**args)
    except (SatelliteNotFound, TLEUnavailable, weather.PlaceNotFound, ValueError, TypeError) as exc:
        return {"error": str(exc)}
    except requests.RequestException as exc:
        return {"error": f"Network error while calling an external service: {exc}"}
