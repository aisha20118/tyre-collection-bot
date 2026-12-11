"""
Geocoding and distance calculation for Dein Reifenprofi.

Uses Nominatim (OpenStreetMap) — free, no API key required.
Straight-line distance * 1.25 approximates road distance well enough
for the 150 km threshold decision.
"""
from __future__ import annotations

import logging
import time

from geopy.distance import geodesic
from geopy.geocoders import Nominatim

log = logging.getLogger(__name__)

# Langenhahner Str. 40, 56457 Westerburg
WESTERBURG = (50.6864, 7.9930)

ROAD_FACTOR = 1.25          # crow-flies → road distance
AVG_SPEED_KMH = 85.0        # average German driving speed (Autobahn + Landstrasse mix)

_geolocator = Nominatim(user_agent="dein-reifenprofi-bot/1.0", timeout=6)

# In-process cache so we never geocode the same string twice
_cache: dict[str, tuple[float, float] | None] = {}


def geocode(address: str) -> tuple[float, float] | None:
    """Return (lat, lon) for an address string, or None if lookup fails."""
    key = address.lower().strip()
    if key in _cache:
        return _cache[key]

    result = None
    try:
        time.sleep(1.1)  # Nominatim ToS: max 1 request / second
        loc = _geolocator.geocode(address + ", Deutschland")
        if loc is None:
            loc = _geolocator.geocode(address)  # fallback without country
        if loc:
            result = (loc.latitude, loc.longitude)
    except Exception as exc:
        log.warning("Geocode failed for %r: %s", address, exc)

    _cache[key] = result
    return result


def road_distance_km(coords: tuple[float, float]) -> float:
    """Estimated road distance in km from Westerburg to coords."""
    straight_line = geodesic(WESTERBURG, coords).km
    return round(straight_line * ROAD_FACTOR, 1)


def distance_from_address(address: str) -> float | None:
    """
    Full pipeline: address string → estimated road distance in km.
    Returns None if geocoding fails (e.g. too vague an address).
    """
    coords = geocode(address)
    if coords is None:
        return None
    return road_distance_km(coords)


def drive_time_minutes(road_km: float) -> int:
    """Estimated drive time from Westerburg in whole minutes."""
    return round(road_km / AVG_SPEED_KMH * 60)


def coords_for_address(address: str) -> tuple[float | None, float | None, float | None]:
    """
    Returns (lat, lon, distanz_km) — all None if geocoding fails.
    Convenience wrapper for database storage.
    """
    coords = geocode(address)
    if coords is None:
        return None, None, None
    lat, lon = coords
    dist = road_distance_km(coords)
    return lat, lon, dist
