"""Tính khoảng cách và lộ trình.

Ưu tiên gọi OSRM (đường đi thực tế). Nếu OSRM lỗi, quá thời gian hoặc bị tắt
thì dùng phương án dự phòng: đường chim bay x hệ số đường vòng.
Mọi nơi trong hệ thống chỉ gọi get_route(), nên đổi cách tính không phải sửa nghiệp vụ.
"""
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

import httpx

from app.core.config import settings


@dataclass
class RouteInfo:
    distance_km: float
    duration_min: float
    source: str                      # "osrm" hoặc "fallback"
    geometry: dict | None = None     # GeoJSON LineString (khi with_geometry=True)


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Khoảng cách đường chim bay giữa hai tọa độ (km)."""
    r = 6371.0088
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * r * asin(sqrt(a))


def _from_osrm(p1, p2, with_geometry: bool) -> RouteInfo | None:
    url = f"{settings.osrm_url.rstrip('/')}/route/v1/driving/{p1[0]},{p1[1]};{p2[0]},{p2[1]}"
    params = {"overview": "full" if with_geometry else "false", "geometries": "geojson"}
    try:
        resp = httpx.get(url, params=params, timeout=settings.osrm_timeout)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != "Ok" or not data.get("routes"):
            return None
        route = data["routes"][0]
        return RouteInfo(
            distance_km=round(route["distance"] / 1000, 2),
            duration_min=round(route["duration"] / 60, 1),
            source="osrm",
            geometry=route.get("geometry") if with_geometry else None,
        )
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def _fallback(p1, p2, with_geometry: bool) -> RouteInfo:
    km = round(haversine_km(p1[0], p1[1], p2[0], p2[1]) * settings.detour_factor, 2)
    minutes = round(km / settings.fallback_speed_kmh * 60, 1)
    geometry = {"type": "LineString", "coordinates": [list(p1), list(p2)]} if with_geometry else None
    return RouteInfo(distance_km=km, duration_min=minutes, source="fallback", geometry=geometry)


def get_route(p1: tuple[float, float], p2: tuple[float, float], with_geometry: bool = False) -> RouteInfo:
    """p1, p2 = (kinh độ, vĩ độ)."""
    if settings.osrm_enabled:
        info = _from_osrm(p1, p2, with_geometry)
        if info is not None:
            return info
    return _fallback(p1, p2, with_geometry)