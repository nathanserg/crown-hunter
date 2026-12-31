"""Distances on the Earth."""

import math
from dataclasses import dataclass

EARTH_RADIUS_M = 6_371_000


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


@dataclass(frozen=True)
class Circle:
    lat: float
    lng: float
    radius_m: float

    def bbox(self) -> tuple[float, float, float, float]:
        """(south, west, north, east) enclosing the circle."""
        dlat = math.degrees(self.radius_m / EARTH_RADIUS_M)
        dlng = dlat / max(math.cos(math.radians(self.lat)), 1e-6)
        return self.lat - dlat, self.lng - dlng, self.lat + dlat, self.lng + dlng

    def contains(self, lat: float, lng: float) -> bool:
        return haversine_m(self.lat, self.lng, lat, lng) <= self.radius_m
