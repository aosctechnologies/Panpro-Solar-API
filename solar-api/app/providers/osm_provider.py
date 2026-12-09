"""OpenStreetMap building footprint provider via Overpass API."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import httpx
from shapely.geometry import Point, Polygon

from app.core.config import get_settings
from app.providers.geo_utils import LocalMetricFrame

DEFAULT_BUILDING_HEIGHT_M = 7.5
METERS_PER_LEVEL = 3.2
HOME_MATCH_MAX_M = 40.0


@dataclass(frozen=True, slots=True)
class OsmBuilding:
    """Building footprint in local meters with estimated height and optional name."""

    osm_id: str
    polygon: Polygon
    height_m: float
    is_target: bool
    name: str | None = None


def _parse_height_m(tags: dict[str, Any]) -> float:
    """Extract building height from OSM tags with sensible fallback."""
    raw_h = tags.get("height")
    if isinstance(raw_h, str):
        cleaned = raw_h.lower().replace("m", "").strip()
        try:
            val = float(cleaned)
            if 1.5 <= val <= 400.0:
                return val
        except ValueError:
            pass

    raw_levels = tags.get("building:levels")
    if isinstance(raw_levels, str):
        try:
            levels = float(raw_levels.strip())
            if 0.5 <= levels <= 120.0:
                return max(3.0, levels * METERS_PER_LEVEL)
        except ValueError:
            pass

    return DEFAULT_BUILDING_HEIGHT_M


def parse_overpass_buildings(
    payload: dict[str, Any],
    frame: LocalMetricFrame,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Parse Overpass JSON response into (target_building, neighbor_buildings), supporting inner courtyards."""
    nodes: dict[int, tuple[float, float]] = {}
    ways: dict[int, list[tuple[float, float]]] = {}
    elements = payload.get("elements", [])

    for el in elements:
        if el.get("type") == "node":
            nodes[int(el["id"])] = (float(el["lon"]), float(el["lat"]))

    for el in elements:
        if el.get("type") == "way":
            node_ids = el.get("nodes", [])
            w_coords: list[tuple[float, float]] = []
            for nid in node_ids:
                pt = nodes.get(int(nid))
                if pt is not None:
                    w_coords.append(frame.lonlat_to_local(pt[0], pt[1]))
            if len(w_coords) >= 3:
                if w_coords[0] != w_coords[-1]:
                    w_coords.append(w_coords[0])
                ways[int(el["id"])] = w_coords

    candidates: list[tuple[str, Polygon, float, float]] = []
    origin = Point(0.0, 0.0)
    handled_way_ids: set[int] = set()

    # 1. Process Multipolygon Relations (buildings with interior courtyards/holes)
    for el in elements:
        if el.get("type") != "relation":
            continue
        tags = el.get("tags", {})
        if "building" not in tags and tags.get("type") != "multipolygon":
            continue

        outer_rings: list[list[tuple[float, float]]] = []
        inner_rings: list[list[tuple[float, float]]] = []

        for member in el.get("members", []):
            if member.get("type") != "way":
                continue
            ref_id = int(member.get("ref", 0))
            role = member.get("role", "outer")
            w_pts = ways.get(ref_id)
            if not w_pts or len(w_pts) < 4:
                continue

            handled_way_ids.add(ref_id)
            if role == "outer":
                outer_rings.append(w_pts)
            elif role == "inner":
                inner_rings.append(w_pts)

        for outer_shell in outer_rings:
            try:
                poly = Polygon(shell=outer_shell, holes=inner_rings if inner_rings else None)
                if not poly.is_valid:
                    poly = poly.buffer(0)
            except Exception:
                continue

            if isinstance(poly, Polygon) and not poly.is_empty and poly.area >= 4.0:
                dist = 0.0 if poly.contains(origin) else float(poly.distance(origin))
                bldg_name = str(tags.get("name")) if tags.get("name") else None
                candidates.append((str(el["id"]), poly, _parse_height_m(tags), dist, bldg_name))

    # 2. Process Standalone Building Ways (not part of a multipolygon relation)
    for el in elements:
        if el.get("type") != "way":
            continue
        wid = int(el["id"])
        if wid in handled_way_ids:
            continue
        tags = el.get("tags", {})
        if "building" not in tags:
            continue

        coords = ways.get(wid)
        if not coords or len(coords) < 4:
            continue

        try:
            poly = Polygon(coords)
            if not poly.is_valid:
                poly = poly.buffer(0)
        except Exception:
            continue

        if not isinstance(poly, Polygon) or poly.is_empty or poly.area < 4.0:
            continue
        dist = 0.0 if poly.contains(origin) else float(poly.distance(origin))
        bldg_name = str(tags.get("name")) if tags.get("name") else None
        candidates.append((str(wid), poly, _parse_height_m(tags), dist, bldg_name))

    from app.providers.building_selector import select_primary_dwelling

    return select_primary_dwelling(candidates)


async def fetch_osm_buildings(
    lat: float,
    lon: float,
    radius_m: float,
    frame: LocalMetricFrame,
    target_building_id: str | None = None,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Fetch building footprints using AU state cadastres, ML footprints, OpenFreeMap, then Overpass."""
    # 1. Authoritative Australian State Cadastral Building Footprints (ACT / WA)
    from app.providers.au_building_provider import fetch_au_buildings

    try:
        target, neighbors = await fetch_au_buildings(lat, lon, radius_m, frame, target_building_id=target_building_id)
        if target.osm_id != "placeholder-target" and float(target.polygon.distance(Point(0.0, 0.0))) <= 32.0:
            return target, neighbors
    except Exception:
        pass

    # 2. Universal Microsoft Global ML + Overture Maps Building Footprints (Australia-wide & Global)
    from app.providers.ml_footprint_provider import fetch_ml_buildings

    try:
        target, neighbors = await fetch_ml_buildings(lat, lon, radius_m, frame, target_building_id=target_building_id)
        if target.osm_id != "placeholder-target":
            return target, neighbors
    except Exception:
        pass

    # 2b. Regional Australian Government Building Footprints (ACT, QLD, WA)
    from app.providers.au_regional_buildings_provider import fetch_au_regional_buildings

    try:
        au_target, au_neighbors = await fetch_au_regional_buildings(lat, lon, radius_m, frame)
        if au_target is not None:
            return au_target, au_neighbors
    except Exception:
        pass

    # 3. Secondary fallback: High-speed authentic vector tiles from OpenFreeMap
    from app.providers.openfreemap_provider import fetch_openfreemap_buildings

    try:
        target, neighbors = await fetch_openfreemap_buildings(lat, lon, radius_m, frame)
        if target.osm_id != "placeholder-target":
            return target, neighbors
    except Exception:
        pass

    settings = get_settings()
    r = max(20, int(math.ceil(radius_m)))
    query = (
        f"[out:json][timeout:12];"
        f"("
        f'way["building"](around:{r},{lat},{lon});'
        f'relation["building"](around:{r},{lat},{lon});'
        f");"
        f"out body;>;out skel qt;"
    )
    headers = {
        "User-Agent": "solar-api/0.1.0 (solar-analysis-service)",
        "Accept": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=min(settings.http_timeout_seconds, 8.0)) as client:
            resp = await client.post(settings.overpass_url, data={"data": query}, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except Exception:
        # Graceful degradation when Overpass is overloaded or rate-limited
        payload = {"elements": []}

    target, neighbors = parse_overpass_buildings(payload, frame)
    if target.osm_id != "placeholder-target":
        return target, neighbors

    # 5. AI Roof Segmentation fallback (HuggingFace) when no GIS/ML/OSM roof footprint exists
    from app.providers.ai_roof_provider import fetch_ai_roof_footprint

    try:
        ai_target = await fetch_ai_roof_footprint(lat, lon, frame)
        if ai_target is not None:
            return ai_target, []
    except Exception:
        pass

    # 6. Last-resort GIS cadastral parcel fallback (ACT / NSW / QLD / AU starter)
    from app.providers.au_building_provider import fetch_au_cadastral_parcels

    try:
        parcel_target, parcel_neighbors = await fetch_au_cadastral_parcels(
            lat, lon, radius_m, frame, target_building_id=target_building_id
        )
        if parcel_target.osm_id != "placeholder-target":
            return parcel_target, parcel_neighbors
    except Exception:
        pass

    return target, neighbors
