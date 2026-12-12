"""Orbit calculations: current position and visible passes over an observer."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
from skyfield.api import EarthSatellite, wgs84

from mission_control.common import ts
from mission_control.sun import is_sunlit, sun_altitude_deg, sun_direction_eci

_COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

# Sun must be at least this far below the horizon for the sky to be dark enough (civil twilight ends at -6).
DARK_SKY_SUN_ALTITUDE_DEG = -6.0


def compass(azimuth_deg: float) -> str:
    return _COMPASS[int((azimuth_deg + 11.25) // 22.5) % 16]


def classify_visibility(sunlit: bool, sun_alt_deg: float) -> str:
    if sun_alt_deg > DARK_SKY_SUN_ALTITUDE_DEG:
        return "daylight_sky_too_bright"
    if not sunlit:
        return "satellite_in_earth_shadow"
    return "visible_to_naked_eye"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def current_position(sat: EarthSatellite, when_utc: datetime | None = None) -> dict:
    when_utc = when_utc or datetime.now(timezone.utc)
    t = ts.from_datetime(when_utc)
    geo = sat.at(t)
    sub = wgs84.subpoint(geo)
    speed = float(np.linalg.norm(geo.velocity.km_per_s))
    return {
        "time_utc": _iso(when_utc),
        "latitude_deg": round(sub.latitude.degrees, 3),
        "longitude_deg": round(sub.longitude.degrees, 3),
        "altitude_km": round(sub.elevation.km, 1),
        "speed_km_per_s": round(speed, 2),
    }


def _describe_pass(sat, observer, rise, peak, set_, tz: ZoneInfo) -> dict:
    diff = sat - observer
    peak_alt, peak_az, _ = diff.at(peak).altaz()
    _, rise_az, _ = diff.at(rise).altaz()
    _, set_az, _ = diff.at(set_).altaz()

    sun_unit = sun_direction_eci(peak)
    sunlit = bool(is_sunlit(sat.at(peak).position.km, sun_unit))
    sun_alt = float(sun_altitude_deg(observer.at(peak).position.km, sun_unit))

    peak_dt = peak.utc_datetime()
    rise_dt, set_dt = rise.utc_datetime(), set_.utc_datetime()
    return {
        "rise_utc": _iso(rise_dt),
        "peak_utc": _iso(peak_dt),
        "set_utc": _iso(set_dt),
        "peak_local": peak_dt.astimezone(tz).strftime("%a %d %b %Y, %H:%M:%S %Z"),
        "duration_seconds": int(round((set_dt - rise_dt).total_seconds())),
        "rise_direction": f"{compass(rise_az.degrees)} ({rise_az.degrees:.0f} deg)",
        "peak_direction": f"{compass(peak_az.degrees)} ({peak_az.degrees:.0f} deg)",
        "set_direction": f"{compass(set_az.degrees)} ({set_az.degrees:.0f} deg)",
        "peak_elevation_deg": round(peak_alt.degrees, 1),
        "sun_altitude_deg": round(sun_alt, 1),
        "satellite_sunlit": sunlit,
        "visibility": classify_visibility(sunlit, sun_alt),
    }


def find_passes(
    sat: EarthSatellite,
    latitude: float,
    longitude: float,
    start_utc: datetime,
    days: float = 3,
    min_elevation_deg: float = 10.0,
    tz: str = "UTC",
    max_passes: int = 25,
) -> list[dict]:
    """Find passes of `sat` above `min_elevation_deg` for an observer on the ground."""
    observer = wgs84.latlon(latitude, longitude)
    t0 = ts.from_datetime(start_utc)
    t1 = ts.from_datetime(start_utc + timedelta(days=days))
    times, events = sat.find_events(observer, t0, t1, altitude_degrees=min_elevation_deg)
    zone = ZoneInfo(tz)

    passes: list[dict] = []
    current: dict = {}
    for t, event in zip(times, events):
        if event == 0:  # rise
            current = {"rise": t}
        elif event == 1 and "rise" in current:  # culmination
            current["peak"] = t
        elif event == 2 and "peak" in current:  # set
            passes.append(_describe_pass(sat, observer, current["rise"], current["peak"], t, zone))
            current = {}
        else:  # pass already in progress at window start: skip it
            current = {}
    return passes[:max_passes]
