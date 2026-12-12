import numpy as np
from datetime import datetime, timezone

from mission_control.common import ts
from mission_control.sun import is_sunlit, sun_altitude_deg, sun_direction_eci


def declination_deg(dt):
    s = sun_direction_eci(ts.from_datetime(dt))
    return float(np.degrees(np.arcsin(s[2])))


def test_declination_at_march_equinox_is_near_zero():
    assert abs(declination_deg(datetime(2026, 3, 20, 14, 46, tzinfo=timezone.utc))) < 0.1


def test_declination_at_june_solstice_is_about_23_4():
    assert abs(declination_deg(datetime(2026, 6, 21, 8, 24, tzinfo=timezone.utc)) - 23.44) < 0.1


def test_sun_direction_is_unit_vector():
    s = sun_direction_eci(ts.from_datetime(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    assert abs(np.linalg.norm(s) - 1.0) < 1e-9


def test_shadow_model():
    sun = np.array([1.0, 0.0, 0.0])
    assert is_sunlit(np.array([7000.0, 0.0, 0.0]), sun)       # between Earth and Sun
    assert not is_sunlit(np.array([-7000.0, 0.0, 0.0]), sun)  # directly behind Earth
    assert is_sunlit(np.array([-7000.0, 7000.0, 0.0]), sun)   # behind, but outside the shadow cylinder


def test_sun_altitude_overhead_and_below_horizon():
    sun = np.array([1.0, 0.0, 0.0])
    assert abs(sun_altitude_deg(np.array([6378.0, 0.0, 0.0]), sun) - 90) < 1e-6
    assert sun_altitude_deg(np.array([-6378.0, 0.0, 0.0]), sun) < -89
