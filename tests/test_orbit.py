from datetime import datetime, timezone

from mission_control import orbit
from tests.conftest import TEST_EPOCH_START

START = datetime.fromisoformat(TEST_EPOCH_START.replace("Z", "+00:00"))
PRAYAGRAJ = (25.4358, 81.8463)


def test_current_position_is_physically_sensible(iss):
    pos = orbit.current_position(iss, START)
    assert 330 < pos["altitude_km"] < 450
    assert abs(pos["latitude_deg"]) <= 51.7
    assert 7.4 < pos["speed_km_per_s"] < 7.9


def test_find_passes_returns_ordered_complete_passes(iss):
    passes = orbit.find_passes(iss, *PRAYAGRAJ, start_utc=START, days=3, min_elevation_deg=10, tz="Asia/Kolkata")
    assert len(passes) >= 3
    for p in passes:
        assert p["rise_utc"] < p["peak_utc"] < p["set_utc"]
        assert p["peak_elevation_deg"] >= 10
        assert 0 < p["duration_seconds"] < 1200
        assert p["visibility"] in {"visible_to_naked_eye", "daylight_sky_too_bright", "satellite_in_earth_shadow"}
        assert "IST" in p["peak_local"]
    peaks = [p["peak_utc"] for p in passes]
    assert peaks == sorted(peaks)


def test_higher_elevation_threshold_gives_fewer_passes(iss):
    low = orbit.find_passes(iss, *PRAYAGRAJ, start_utc=START, days=3, min_elevation_deg=10)
    high = orbit.find_passes(iss, *PRAYAGRAJ, start_utc=START, days=3, min_elevation_deg=40)
    assert len(high) < len(low)


def test_classify_visibility():
    assert orbit.classify_visibility(True, 30) == "daylight_sky_too_bright"
    assert orbit.classify_visibility(False, -20) == "satellite_in_earth_shadow"
    assert orbit.classify_visibility(True, -20) == "visible_to_naked_eye"


def test_compass_points():
    assert orbit.compass(0) == "N"
    assert orbit.compass(90) == "E"
    assert orbit.compass(225) == "SW"
    assert orbit.compass(359) == "N"
