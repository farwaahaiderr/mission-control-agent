"""Shared objects."""
from pathlib import Path

from skyfield.api import load

#  (no downloads needed).
ts = load.timescale()

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "cache"
