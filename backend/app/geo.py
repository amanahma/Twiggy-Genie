import math

from app.config import settings

DEFAULT_CITY_POINTS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lng2 - lng1)
    a = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    return radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def travel_minutes(distance_km: float) -> int:
    return math.ceil(distance_km / settings.travel_speed_kmh * 60) + settings.travel_handoff_minutes


def user_location(profile: object) -> tuple[float, float]:
    lat = getattr(profile, "lat", None)
    lng = getattr(profile, "lng", None)
    if lat is not None and lng is not None:
        return float(lat), float(lng)
    city = getattr(profile, "city", None)
    return DEFAULT_CITY_POINTS.get(city, DEFAULT_CITY_POINTS["Bengaluru"])


def distance_to_user(restaurant: object, profile: object) -> float:
    lat, lng = user_location(profile)
    return haversine_km(float(getattr(restaurant, "lat")), float(getattr(restaurant, "lng")), lat, lng)
