"""Delivery time = dish prep time + travel time from restaurant to customer."""

import math

from .config import get_settings

# A few well-known localities per city, so a customer can set a location without a
# geocoding service. Coordinates are approximate locality centres.
LOCALITIES: dict[str, dict[str, tuple[float, float]]] = {
    "Bengaluru": {
        "MG Road": (12.9756, 77.6066), "Indiranagar": (12.9784, 77.6408), "Koramangala": (12.9352, 77.6245),
        "Jayanagar": (12.9299, 77.5826), "Basavanagudi": (12.9422, 77.5738), "Malleshwaram": (13.0035, 77.5709),
    },
    "Mumbai": {
        "Bandra West": (19.0596, 72.8295), "Dadar": (19.0178, 72.8478), "Andheri East": (19.1155, 72.8727),
        "Powai": (19.1176, 72.9060), "Kurla": (19.0726, 72.8845),
    },
    "Delhi": {
        "Connaught Place": (28.6315, 77.2167), "Karol Bagh": (28.6514, 77.1907), "Hauz Khas": (28.5494, 77.2001),
        "Lajpat Nagar": (28.5677, 77.2433), "Chanakyapuri": (28.5944, 77.1890),
    },
    "Hyderabad": {
        "Banjara Hills": (17.4156, 78.4347), "Abids": (17.3891, 78.4767), "Charminar": (17.3616, 78.4747),
        "Himayatnagar": (17.4010, 78.4890), "Begumpet": (17.4447, 78.4664),
    },
    "Chennai": {
        "T Nagar": (13.0418, 80.2341), "Mylapore": (13.0339, 80.2676), "Egmore": (13.0732, 80.2609),
        "Anna Nagar": (13.0850, 80.2101), "Triplicane": (13.0588, 80.2756),
    },
    "Pune": {
        "Shivajinagar": (18.5308, 73.8475), "Koregaon Park": (18.5362, 73.8940), "Kothrud": (18.5074, 73.8077),
        "Camp": (18.5122, 73.8800), "Swargate": (18.5018, 73.8636),
    },
}  # fmt: skip
CITIES = tuple(LOCALITIES)
_CITY_ALIASES = {
    "bangalore": "Bengaluru", "bengalooru": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi",
    "madras": "Chennai", "poona": "Pune",
}  # fmt: skip


def normalize_city(value: str) -> str:
    v = value.strip().lower()
    for c in CITIES:
        if c.lower() == v:
            return c
    if v in _CITY_ALIASES:
        return _CITY_ALIASES[v]
    raise ValueError(f"Twiggy delivers in {', '.join(CITIES)}.")


def default_location(city: str) -> tuple[str, float, float]:
    name, (lat, lng) = next(iter(LOCALITIES[city].items()))
    return f"{name}, {city}", lat, lng


def nearest_city(lat: float, lng: float) -> tuple[str, float]:
    best = min(CITIES, key=lambda c: distance_km(lat, lng, *next(iter(LOCALITIES[c].values()))))
    return best, distance_km(lat, lng, *next(iter(LOCALITIES[best].values())))


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    )
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def travel_minutes(km: float) -> int:
    s = get_settings()
    return max(1, math.ceil(km * s.road_factor / s.rider_kmph * 60))
