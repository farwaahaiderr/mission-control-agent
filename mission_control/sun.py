"""Low-precision Sun position and satellite shadow model.

Uses the Astronomical Almanac low-precision solar coordinates (about 0.01 degree accuracy)
and a cylindrical Earth-shadow model. That is plenty for deciding whether a satellite
pass is *visible to the naked eye*, and it means the project needs no ephemeris download.
"""
from __future__ import annotations

import numpy as np

EARTH_RADIUS_KM = 6378.137


def sun_direction_eci(t) -> np.ndarray:
    """Unit vector from Earth to the Sun in an equatorial (ECI) frame.

    `t` is a Skyfield Time (scalar or array). Returns shape (3,) or (3, N).
    """
    n = np.asarray(t.tt, dtype=float) - 2451545.0
    mean_lon = np.radians((280.460 + 0.9856474 * n) % 360.0)
    mean_anom = np.radians((357.528 + 0.9856003 * n) % 360.0)
    ecl_lon = (
        mean_lon
        + np.radians(1.915) * np.sin(mean_anom)
        + np.radians(0.020) * np.sin(2 * mean_anom)
    )
    obliquity = np.radians(23.439 - 0.0000004 * n)
    x = np.cos(ecl_lon)
    y = np.cos(obliquity) * np.sin(ecl_lon)
    z = np.sin(obliquity) * np.sin(ecl_lon)
    return np.array([x, y, z])


def is_sunlit(sat_pos_km: np.ndarray, sun_unit: np.ndarray):
    """True where the satellite is NOT inside Earth's cylindrical shadow."""
    along = np.sum(sat_pos_km * sun_unit, axis=0)
    perpendicular = np.linalg.norm(sat_pos_km - along * sun_unit, axis=0)
    in_shadow = (along < 0) & (perpendicular < EARTH_RADIUS_KM)
    return ~in_shadow


def sun_altitude_deg(observer_pos_km: np.ndarray, sun_unit: np.ndarray):
    """Approximate altitude of the Sun above the observer's horizon, in degrees."""
    up = observer_pos_km / np.linalg.norm(observer_pos_km, axis=0)
    sin_alt = np.sum(up * sun_unit, axis=0)
    return np.degrees(np.arcsin(np.clip(sin_alt, -1.0, 1.0)))
