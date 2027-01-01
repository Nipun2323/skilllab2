"""Bangalore points of interest the model predicts over.

Coordinates are approximate centroids (good to a few hundred metres), picked so
that distances between places are realistic. They are not survey-grade.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# Rough bounding box of the Bangalore urban region (incl. the airport).
BBOX = {"lat_min": 12.70, "lat_max": 13.30, "lng_min": 77.35, "lng_max": 77.90}

# Categories drive the synthetic routines in simulate.py.
RESIDENTIAL = "residential"
TECH_PARK = "tech_park"
COMMERCIAL = "commercial"
MALL = "mall"
FOOD = "food"
LEISURE = "leisure"
EDUCATION = "education"
TRANSIT = "transit"
HEALTH = "health"
WORSHIP = "worship"


@dataclass(frozen=True)
class Location:
    id: int
    name: str
    category: str
    lat: float
    lng: float
    area: str


_RAW = [
    # name, category, lat, lng, area
    ("Koramangala", RESIDENTIAL, 12.9352, 77.6245, "South-East"),
    ("Indiranagar", RESIDENTIAL, 12.9784, 77.6408, "East"),
    ("HSR Layout", RESIDENTIAL, 12.9116, 77.6474, "South-East"),
    ("Whitefield", RESIDENTIAL, 12.9698, 77.7500, "East"),
    ("Jayanagar", RESIDENTIAL, 12.9250, 77.5938, "South"),
    ("JP Nagar", RESIDENTIAL, 12.9063, 77.5857, "South"),
    ("BTM Layout", RESIDENTIAL, 12.9166, 77.6101, "South"),
    ("Marathahalli", RESIDENTIAL, 12.9569, 77.7011, "East"),
    ("Hebbal", RESIDENTIAL, 13.0358, 77.5970, "North"),
    ("Malleshwaram", RESIDENTIAL, 13.0031, 77.5643, "North-West"),
    ("Rajajinagar", RESIDENTIAL, 12.9910, 77.5525, "West"),
    ("Yelahanka", RESIDENTIAL, 13.1007, 77.5963, "North"),
    ("Bellandur", RESIDENTIAL, 12.9260, 77.6762, "South-East"),
    ("Banashankari", RESIDENTIAL, 12.9255, 77.5468, "South-West"),
    ("Electronic City", TECH_PARK, 12.8452, 77.6602, "South"),
    ("Manyata Tech Park", TECH_PARK, 13.0475, 77.6203, "North"),
    ("Embassy Tech Village (ORR)", TECH_PARK, 12.9330, 77.6907, "South-East"),
    ("Bagmane Tech Park", TECH_PARK, 12.9806, 77.6617, "East"),
    ("ITPL Whitefield", TECH_PARK, 12.9857, 77.7364, "East"),
    ("Wipro Sarjapur Road", TECH_PARK, 12.9121, 77.6846, "South-East"),
    ("MG Road", COMMERCIAL, 12.9756, 77.6066, "Central"),
    ("Brigade Road", COMMERCIAL, 12.9719, 77.6070, "Central"),
    ("Commercial Street", COMMERCIAL, 12.9822, 77.6083, "Central"),
    ("UB City", COMMERCIAL, 12.9716, 77.5960, "Central"),
    ("Phoenix Marketcity", MALL, 12.9975, 77.6964, "East"),
    ("Orion Mall", MALL, 13.0111, 77.5550, "West"),
    ("Nexus Koramangala (Forum)", MALL, 12.9346, 77.6113, "South-East"),
    ("Mantri Square Mall", MALL, 12.9917, 77.5706, "North-West"),
    ("Church Street", FOOD, 12.9754, 77.6050, "Central"),
    ("VV Puram Food Street", FOOD, 12.9487, 77.5738, "South"),
    ("Indiranagar 100ft Road", FOOD, 12.9719, 77.6412, "East"),
    ("Koramangala 5th Block", FOOD, 12.9345, 77.6190, "South-East"),
    ("Cubbon Park", LEISURE, 12.9763, 77.5929, "Central"),
    ("Lalbagh Botanical Garden", LEISURE, 12.9507, 77.5848, "South"),
    ("Bangalore Palace", LEISURE, 12.9988, 77.5921, "North"),
    ("M. Chinnaswamy Stadium", LEISURE, 12.9788, 77.5996, "Central"),
    ("Christ University", EDUCATION, 12.9343, 77.6060, "South-East"),
    ("IISc Bangalore", EDUCATION, 13.0219, 77.5671, "North"),
    ("Kempegowda International Airport", TRANSIT, 13.1986, 77.7066, "North"),
    ("KSR Bengaluru City Station (Majestic)", TRANSIT, 12.9781, 77.5695, "Central"),
    ("Manipal Hospital (Old Airport Rd)", HEALTH, 12.9583, 77.6487, "East"),
    ("ISKCON Temple Rajajinagar", WORSHIP, 13.0098, 77.5511, "West"),
    # South Bangalore additions (appended so existing ids stay stable).
    # BMSCE: Bull Temple Road, Basavanagudi (Wikipedia gives 12.94 N, 77.57 E rounded).
    ("BMS College of Engineering (BMSCE)", EDUCATION, 12.9412, 77.5655, "South"),
    # Vidyapeetha Circle: OpenStreetMap bus-stop node at 12.93552, 77.56051.
    ("Vidyapeetha Circle", RESIDENTIAL, 12.9355, 77.5605, "South"),
    ("Gandhi Bazaar", FOOD, 12.9447, 77.5716, "South"),
]

LOCATIONS: list[Location] = [
    Location(i, name, cat, lat, lng, area) for i, (name, cat, lat, lng, area) in enumerate(_RAW)
]
N_LOCATIONS = len(LOCATIONS)
BY_NAME = {loc.name.lower(): loc for loc in LOCATIONS}


def by_category(category: str) -> list[Location]:
    return [loc for loc in LOCATIONS if loc.category == category]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def distance_km(a: Location, b: Location) -> float:
    return haversine_km(a.lat, a.lng, b.lat, b.lng)


def in_bangalore(lat: float, lng: float) -> bool:
    return BBOX["lat_min"] <= lat <= BBOX["lat_max"] and BBOX["lng_min"] <= lng <= BBOX["lng_max"]


def nearest(lat: float, lng: float) -> tuple[Location, float]:
    """Snap a GPS fix to the closest known location. Returns (location, km)."""
    best = min(LOCATIONS, key=lambda loc: haversine_km(lat, lng, loc.lat, loc.lng))
    return best, haversine_km(lat, lng, best.lat, best.lng)


def find_by_name(query: str) -> Location | None:
    q = query.strip().lower()
    if not q:
        return None
    if q in BY_NAME:
        return BY_NAME[q]
    matches = [loc for loc in LOCATIONS if q in loc.name.lower()]
    return matches[0] if len(matches) == 1 else (matches[0] if matches else None)
