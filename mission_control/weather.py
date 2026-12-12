"""Geocoding and cloud-cover forecasts via Open-Meteo (free, no API key)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


class PlaceNotFound(Exception):
    pass


def geocode(place: str) -> dict:
    # The geocoder matches on the place name only, so drop anything after a comma ("Delhi, India" -> "Delhi").
    name = place.split(",")[0].strip()
    resp = requests.get(
        GEOCODE_URL,
        params={"name": name, "count": 1, "language": "en", "format": "json"},
        timeout=10,
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        raise PlaceNotFound(f"Could not find a place called '{place}'.")
    p = results[0]
    return {
        "name": p["name"],
        "region": p.get("admin1"),
        "country": p.get("country"),
        "latitude": p["latitude"],
        "longitude": p["longitude"],
        "timezone": p.get("timezone", "UTC"),
    }


def describe_sky(cloud_cover_pct: float) -> str:
    if cloud_cover_pct < 25:
        return "mostly clear"
    if cloud_cover_pct < 60:
        return "partly cloudy"
    if cloud_cover_pct < 85:
        return "mostly cloudy"
    return "overcast"


def lookup_hourly(hourly: dict, times_utc: list[str]) -> list[dict]:
    """Match each requested UTC time to the nearest hourly forecast entry."""
    index = {t: i for i, t in enumerate(hourly["time"])}  # Open-Meteo times look like 2026-12-12T14:00
    out = []
    for raw in times_utc:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            out.append({"time_utc": raw, "error": "Invalid time format. Use ISO 8601, e.g. 2026-12-12T14:30:00Z."})
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
        nearest = (dt + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
        i = index.get(nearest.strftime("%Y-%m-%dT%H:%M"))
        if i is None:
            out.append({"time_utc": raw, "error": "Outside the available forecast range."})
            continue
        cloud = hourly["cloud_cover"][i]
        out.append(
            {
                "time_utc": raw,
                "forecast_hour_utc": nearest.strftime("%Y-%m-%dT%H:%M:00Z"),
                "cloud_cover_pct": cloud,
                "precipitation_probability_pct": hourly["precipitation_probability"][i],
                "sky": describe_sky(cloud) if cloud is not None else "unknown",
            }
        )
    return out


def cloud_forecast(latitude: float, longitude: float, times_utc: list[str]) -> list[dict]:
    resp = requests.get(
        FORECAST_URL,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "cloud_cover,precipitation_probability",
            "timezone": "UTC",
            "forecast_days": 10,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return lookup_hourly(resp.json()["hourly"], times_utc)
