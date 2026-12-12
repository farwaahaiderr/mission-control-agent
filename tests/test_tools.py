from mission_control import tools, weather
from mission_control.tles import parse_tle_text
from tests.conftest import LINE1, LINE2, TEST_EPOCH_START


def test_parse_three_line_tle_with_zero_prefix():
    text = f"0 ISS (ZARYA)\n{LINE1}\n{LINE2}\n"
    assert parse_tle_text(text) == [("ISS (ZARYA)", LINE1, LINE2)]


def test_parse_two_line_tle_and_junk():
    assert parse_tle_text(f"No GP data found\n{LINE1}\n{LINE2}")[0][0] == "No GP data found"
    assert parse_tle_text("No GP data found") == []


def test_unknown_tool_returns_error():
    assert "error" in tools.run_tool("does_not_exist", {})


def test_bad_arguments_return_error_not_exception():
    assert "error" in tools.run_tool("get_satellite_passes", {"satellite": "ISS"})  # missing coordinates
    assert "error" in tools.run_tool(
        "get_satellite_passes", {"satellite": "ISS", "latitude": 123, "longitude": 0}
    )


def test_passes_tool_with_mocked_tle(monkeypatch, iss):
    monkeypatch.setattr(tools, "load_satellite", lambda name: (iss, {"satellite": "ISS (TEST)", "data_source": "test"}))
    out = tools.run_tool(
        "get_satellite_passes",
        {
            "satellite": "ISS",
            "latitude": 25.4358,
            "longitude": 81.8463,
            "timezone_name": "Asia/Kolkata",
            "days": 2,
            "start_utc": TEST_EPOCH_START,
        },
    )
    assert "error" not in out
    assert out["pass_count"] == len(out["passes"]) >= 2
    assert out["visible_pass_count"] <= out["pass_count"]


def test_invalid_timezone_is_reported():
    out = tools.run_tool("get_satellite_passes", {"satellite": "ISS", "latitude": 0, "longitude": 0, "timezone_name": "Mars/Olympus"})
    assert "error" in out and "timezone" in out["error"].lower()


def test_cloud_lookup_matches_nearest_hour():
    hourly = {
        "time": ["2026-12-12T13:00", "2026-12-12T14:00", "2026-12-12T15:00"],
        "cloud_cover": [10, 70, 95],
        "precipitation_probability": [0, 20, 60],
    }
    res = weather.lookup_hourly(hourly, ["2026-12-12T14:20:00Z", "2026-12-12T14:40:00Z", "2030-01-01T00:00:00Z", "garbage"])
    assert res[0]["cloud_cover_pct"] == 70 and res[0]["sky"] == "mostly cloudy"
    assert res[1]["cloud_cover_pct"] == 95 and res[1]["sky"] == "overcast"
    assert "error" in res[2] and "error" in res[3]


def test_passes_tool_accepts_numeric_strings_and_truncates(monkeypatch, iss):
    monkeypatch.setattr(tools, "load_satellite", lambda name: (iss, {"satellite": "ISS (TEST)", "data_source": "test"}))
    out = tools.run_tool(
        "get_satellite_passes",
        {"satellite": "ISS", "latitude": "25.4358", "longitude": "81.8463", "days": 10, "min_elevation_deg": 0, "start_utc": TEST_EPOCH_START},
    )
    assert "error" not in out
    assert len(out["passes"]) <= tools.MAX_PASSES_RETURNED
    assert out["passes_truncated"] == (out["pass_count"] > tools.MAX_PASSES_RETURNED)
