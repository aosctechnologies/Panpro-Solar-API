"""Regional Australian public building-footprint provider (ACT, QLD, WA)."""

from __future__ import annotations

import math
from typing import Any

import httpx
from shapely.geometry import Point, Polygon

from app.core.config import get_settings
from app.providers.geo_utils import LocalMetricFrame
from app.providers.osm_provider import (
    DEFAULT_BUILDING_HEIGHT_M,
    HOME_MATCH_MAX_M,
    METERS_PER_LEVEL,
    OsmBuilding,
)

# Non-overlapping / state-specific bounding boxes (min_lat, max_lat, min_lon, max_lon)
_REGION_BOUNDS: dict[str, tuple[float, float, float, float]] = {
    "act": (-35.95, -35.10, 148.75, 149.42),
    "qld": (-29.18, -9.00, 137.99, 153.56),
    "wa": (-35.14, -13.68, 112.92, 129.00),
}


def _extract_height_m(props: dict[str, Any]) -> float:
    """Extract building height in meters from ArcGIS feature properties if available."""
    for key in ("height_m", "height", "HEIGHT", "BUILDING_HEIGHT", "render_height"):
        val = props.get(key)
        if val is not None:
            try:
                h = float(str(val).lower().replace("m", "").strip())
                if 1.5 <= h <= 400.0:
                    return h
            except ValueError:
                pass

    for key in ("levels", "storeys", "STOREYS", "NUM_STOREYS", "FLOORS"):
        val = props.get(key)
        if val is not None:
            try:
                levels = float(str(val).strip())
                if 0.5 <= levels <= 120.0:
                    return max(3.0, levels * METERS_PER_LEVEL)
            except ValueError:
                pass

    return DEFAULT_BUILDING_HEIGHT_M


def _detect_regions(lat: float, lon: float) -> list[str]:
    """Return matching Australian regions for the given coordinates."""
    matched: list[str] = []
    for region, (min_lat, max_lat, min_lon, max_lon) in _REGION_BOUNDS.items():
        if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
            matched.append(region)
    return matched


def _ring_to_local(ring: list[list[float]], frame: LocalMetricFrame) -> list[tuple[float, float]]:
    """Project a GeoJSON lon/lat ring into local metric coordinates."""
    coords = [frame.lonlat_to_local(float(pt[0]), float(pt[1])) for pt in ring if len(pt) >= 2]
    if len(coords) >= 3 and coords[0] != coords[-1]:
        coords.append(coords[0])
    return coords


def _parse_geojson_buildings(
    features: list[dict[str, Any]],
    frame: LocalMetricFrame,
    prefix: str,
) -> list[OsmBuilding]:
    """Convert GeoJSON Polygon/MultiPolygon features into OsmBuilding instances."""
    buildings: list[OsmBuilding] = []
    for idx, feat in enumerate(features):
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        props = feat.get("properties") or {}

        raw_id = props.get("OBJECTID") or props.get("ID") or props.get("id") or idx
        height_m = _extract_height_m(props)
        name = props.get("BUILDING_TYPE") or props.get("USE_DESCRIPTION") or props.get("NAME")
        name_str = str(name) if name else None

        polygons_raw: list[list[list[list[float]]]] = []
        if gtype == "Polygon" and coords:
            polygons_raw = [coords]
        elif gtype == "MultiPolygon" and coords:
            polygons_raw = coords

        for p_idx, poly_rings in enumerate(polygons_raw):
            if not poly_rings:
                continue
            exterior = _ring_to_local(poly_rings[0], frame)
            if len(exterior) < 4:
                continue
            holes = [
                h for h in (_ring_to_local(r, frame) for r in poly_rings[1:]) if len(h) >= 4
            ]
            poly = Polygon(exterior, holes)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.is_empty or poly.area < 4.0:
                continue

            buildings.append(
                OsmBuilding(
                    osm_id=f"{prefix}-{raw_id}-{p_idx}",
                    polygon=poly,
                    height_m=height_m,
                    is_target=False,
                    name=name_str,
                )
            )
    return buildings


async def _query_arcgis_geojson(
    url: str,
    lat: float,
    lon: float,
    radius_m: float,
    timeout_s: float,
) -> list[dict[str, Any]]:
    """Query an ArcGIS REST endpoint for GeoJSON features within a bounding box."""
    lat_delta = radius_m / 111_320.0
    lon_delta = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(lat))))
    bbox = f"{lon - lon_delta},{lat - lat_delta},{lon + lon_delta},{lat + lat_delta}"

    params = {
        "geometry": bbox,
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "*",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "geojson",
    }
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        resp = await client.get(url, params=params, headers=headers)
        if resp.status_code != 200:
            return []
        data = resp.json()
    return data.get("features", []) if isinstance(data, dict) else []


async def fetch_au_regional_buildings(
    lat: float,
    lon: float,
    radius_m: float,
    frame: LocalMetricFrame,
) -> tuple[OsmBuilding | None, list[OsmBuilding]]:
    """Fetch building footprints from regional Australian ArcGIS REST endpoints."""
    regions = _detect_regions(lat, lon)
    if not regions:
        return None, []

    settings = get_settings()
    timeout_s = min(settings.http_timeout_seconds, 8.0)
    endpoint_map: dict[str, list[tuple[str, str]]] = {
        "act": [(settings.act_buildings_url, "au-act")],
        "qld": [
            (settings.qld_buildings_url, "au-qld"),
            (settings.qld_buildings_topo_url, "au-qld-topo"),
        ],
        "wa": [(settings.wa_buildings_url, "au-wa")],
    }

    all_buildings: list[OsmBuilding] = []
    for region in regions:
        for url, prefix in endpoint_map.get(region, []):
            try:
                features = await _query_arcgis_geojson(url, lat, lon, radius_m, timeout_s)
                if features:
                    parsed = _parse_geojson_buildings(features, frame, prefix)
                    if parsed:
                        all_buildings.extend(parsed)
                        break
            except Exception:
                continue

    if not all_buildings:
        return None, []

    origin = Point(0.0, 0.0)
    candidates = [
        (idx, bldg, bldg.polygon.distance(origin))
        for idx, bldg in enumerate(all_buildings)
        if bldg.polygon.distance(origin) <= HOME_MATCH_MAX_M
    ]
    if not candidates:
        return None, []

    # Prefer the main house (largest area >= 40 m²) within 25 m, otherwise closest
    near_main = [c for c in candidates if c[2] <= 25.0 and c[1].polygon.area >= 40.0]
    if near_main:
        closest_idx = max(near_main, key=lambda c: c[1].polygon.area)[0]
    else:
        closest_idx = min(candidates, key=lambda c: c[2])[0]

    target_raw = all_buildings[closest_idx]
    target = OsmBuilding(
        osm_id=target_raw.osm_id,
        polygon=target_raw.polygon,
        height_m=target_raw.height_m,
        is_target=True,
        name=target_raw.name,
    )
    neighbors = [b for idx, b in enumerate(all_buildings) if idx != closest_idx]
    return target, neighbors
