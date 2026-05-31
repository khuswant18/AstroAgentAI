"""Geocoding tool — resolve a place name to lat/lon/timezone."""

from langchain_core.tools import tool
from geopy.geocoders import Nominatim
from timezonefinder import TimezoneFinder


@tool
def geocode_place(place: str) -> dict:
    """Geocode a place name to latitude, longitude, timezone, and display name.

    Args:
        place: A free-text place name, e.g. "Mumbai, India" or "New York, USA".

    Returns:
        A dict with lat, lon, timezone (IANA), and display_name.
    """
    # First try Nominatim with a better user-agent
    try:
        geolocator = Nominatim(user_agent="astroagent_api_service@example.com", timeout=10)
        location = geolocator.geocode(place)
    except Exception:
        location = None

    # Fallback to Photon if Nominatim fails or returns None
    if location is None:
        try:
            from geopy.geocoders import Photon
            photon_geolocator = Photon(user_agent="astroagent_api_service")
            location = photon_geolocator.geocode(place)
        except Exception:
            pass

    if location is None:
        raise ValueError(
            f"Could not geocode place '{place}'. "
            "Please provide a more specific location (city, country)."
        )

    tf = TimezoneFinder()
    timezone = tf.timezone_at(lat=location.latitude, lng=location.longitude)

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
