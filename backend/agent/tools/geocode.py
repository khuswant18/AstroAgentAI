"""Geocoding tool — resolve a place name to lat/lon/timezone."""

from functools import lru_cache

from langchain_core.tools import tool
from geopy.geocoders import Nominatim, Photon
from timezonefinder import TimezoneFinder

# Nominatim's usage policy requires a real, identifying User-Agent: generic or
# placeholder agents (e.g. "...@example.com") get HTTP 403, which made every
# geocode fail and every chart request with birth details error out.
USER_AGENT = "AstroAgentAI/1.1 (+https://github.com/khuswant18/AstroAgentAI)"

_timezone_finder = TimezoneFinder()


@lru_cache(maxsize=512)
def _geocode(place: str) -> dict:
    """Geocode with Nominatim, falling back to Photon. Successful results are cached
    (as Nominatim's policy asks); failures raise and are not cached."""
    location = None
    try:
        location = Nominatim(user_agent=USER_AGENT, timeout=10).geocode(place)
    except Exception:
        location = None

    # Fallback to Photon if Nominatim fails or returns None (Photon is slower)
    if location is None:
        try:
            location = Photon(user_agent=USER_AGENT, timeout=20).geocode(place)
        except Exception:
            location = None

    if location is None:
        raise ValueError(
            f"Could not geocode place '{place}'. "
            "Please provide a more specific location (city, country)."
        )

    timezone = _timezone_finder.timezone_at(lat=location.latitude, lng=location.longitude)
    if timezone is None:
        raise ValueError(
            f"Could not determine timezone for '{place}' "
            f"(lat={location.latitude}, lon={location.longitude})."
        )

    return {
        "lat": float(location.latitude),
        "lon": float(location.longitude),
        "timezone": str(timezone),
        "display_name": str(location.address),
    }


@tool
def geocode_place(place: str) -> dict:
    """Geocode a place name to latitude, longitude, timezone, and display name.

    Args:
        place: A free-text place name, e.g. "Mumbai, India" or "New York, USA".

    Returns:
        A dict with lat, lon, timezone (IANA), and display_name.
    """
    return dict(_geocode(place.strip()))
