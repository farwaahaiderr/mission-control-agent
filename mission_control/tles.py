"""Fetch and cache satellite orbital elements (TLEs) from CelesTrak."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

import requests
from skyfield.api import EarthSatellite

from mission_control.common import CACHE_DIR, ts

CELESTRAK_URL = "https://celestrak.org/NORAD/elements/gp.php"
CACHE_TTL_SECONDS = 6 * 3600  # CelesTrak asks clients not to poll more often than every couple of hours.
USER_AGENT = "mission-control-agent/0.1 (educational project)"

# Friendly names -> NORAD catalog numbers (avoids ambiguous name searches).
KNOWN_SATELLITES = {
    "iss": 25544,
    "international space station": 25544,
    "zarya": 25544,
    "hubble": 20580,
    "hubble space telescope": 20580,
    "hst": 20580,
    "tiangong": 48274,
    "css": 48274,
    "tianhe": 48274,
}


class SatelliteNotFound(Exception):
    pass


class TLEUnavailable(Exception):
    pass


def parse_tle_text(text: str) -> list[tuple[str, str, str]]:
    """Parse 2-line or 3-line TLE text into (name, line1, line2) tuples."""
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    entries = []
    i = 0
    while i < len(lines) - 1:
        if lines[i].startswith("1 ") and lines[i + 1].startswith("2 "):
            name = "UNKNOWN"
            if i > 0 and not lines[i - 1].startswith(("1 ", "2 ")):
                name = re.sub(r"^0 ", "", lines[i - 1].strip())
            entries.append((name, lines[i].strip(), lines[i + 1].strip()))
            i += 2
        else:
            i += 1
    return entries


def _get_text(params: dict) -> tuple[str, str]:
    """Return (tle_text, source) using a local cache, falling back to stale cache if offline."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = re.sub(r"[^a-z0-9]+", "_", "_".join(f"{k}{v}" for k, v in sorted(params.items())).lower())
    cache_file = CACHE_DIR / f"{key}.tle"

    if cache_file.exists() and time.time() - cache_file.stat().st_mtime < CACHE_TTL_SECONDS:
        return cache_file.read_text(), "cache"
    try:
        resp = requests.get(CELESTRAK_URL, params=params, timeout=15, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        cache_file.write_text(resp.text)
        return resp.text, "celestrak_live"
    except requests.RequestException as exc:
        if cache_file.exists():
            return cache_file.read_text(), "stale_cache"
        raise TLEUnavailable(f"Could not download orbital data from CelesTrak: {exc}") from exc


def load_satellite(query: str) -> tuple[EarthSatellite, dict]:
    """Look up a satellite by common name, NORAD number or name fragment."""
    key = query.strip().lower()
    if not key:
        raise SatelliteNotFound("Empty satellite name.")
    params: dict = {"FORMAT": "tle"}
    if key in KNOWN_SATELLITES:
        params["CATNR"] = KNOWN_SATELLITES[key]
    elif key.isdigit():
        params["CATNR"] = key
    else:
        params["NAME"] = query.strip()

    text, source = _get_text(params)
    entries = parse_tle_text(text)
    if not entries:
        raise SatelliteNotFound(f"No satellite found matching '{query}'.")
    chosen = next((e for e in entries if e[0].lower() == key), entries[0])
    sat = EarthSatellite(chosen[1], chosen[2], chosen[0], ts)

    epoch = sat.epoch.utc_datetime()
    age_days = (datetime.now(timezone.utc) - epoch).total_seconds() / 86400
    info = {
        "satellite": chosen[0],
        "norad_id": sat.model.satnum,
        "data_source": source,
        "tle_epoch_utc": epoch.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tle_age_days": round(age_days, 1),
        "other_matches": [e[0] for e in entries if e[0] != chosen[0]][:4],
    }
    if age_days > 14:
        info["warning"] = "Orbital data is more than 14 days old, so predictions may be inaccurate."
    return sat, info
