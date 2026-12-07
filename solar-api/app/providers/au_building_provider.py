"""Australian Government Cadastral Building Footprint Provider."""

from __future__ import annotations

import logging
import math
from typing import Any

import httpx
from shapely.geometry import Point, Polygon
from shapely.validation import make_valid

from app.core.config import get_settings
from app.providers.building_selector import select_primary_dwelling
from app.providers.geo_utils import LocalMetricFrame
from app.providers.osm_provider import (
    DEFAULT_BUILDING_HEIGHT_M,
    HOME_MATCH_MAX_M,
    OsmBuilding,
)

logger = logging.getLogger(__name__)


def _rings_to_local_polygon(
    rings: list[list[list[float]]],
    frame: LocalMetricFrame,
) -> Polygon | None:
    """Convert GeoJSON WGS84 polygon rings into a valid local-meter Shapely Polygon."""
    if not rings or len(rings[0]) < 3:
        return None

    local_shell = [frame.lonlat_to_local(float(pt[0]), float(pt[1])) for pt in rings[0]]
    if local_shell[0] != local_shell[-1]:
        local_shell.append(local_shell[0])

    local_holes: list[list[tuple[float, float]]] = []
    for hole_ring in rings[1:]:
        if len(hole_ring) < 3:
            continue
        h_local = [frame.lonlat_to_local(float(pt[0]), float(pt[1])) for pt in hole_ring]
        if h_local[0] != h_local[-1]:
            h_local.append(h_local[0])
        if len(h_local) >= 4:
            local_holes.append(h_local)

    try:
        poly = Polygon(shell=local_shell, holes=local_holes if local_holes else None)
        if not poly.is_valid:
            poly = make_valid(poly)
            if hasattr(poly, "geoms"):
                subs = [p for p in poly.geoms if isinstance(p, Polygon) and not p.is_empty]
                poly = max(subs, key=lambda p: p.area) if subs else None
        if isinstance(poly, Polygon) and not poly.is_empty and poly.area >= 4.0:
            return poly
    except Exception as exc:
        logger.debug("Invalid AU footprint geometry skipped: %s", exc)

    return None


def _parse_geojson_buildings(
    geojson_payload: dict[str, Any],
    frame: LocalMetricFrame,
    id_prefix: str,
) -> list[tuple[str, Polygon, float, float, str | None]]:
    """Parse ArcGIS GeoJSON FeatureCollection into candidate building tuples."""
    features = geojson_payload.get("features", [])
    if not isinstance(features, list):
        return []

    origin = Point(0.0, 0.0)
    candidates: list[tuple[str, Polygon, float, float, str | None]] = []

    for idx, feat in enumerate(features):
        if not isinstance(feat, dict):
            continue
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        if not coords:
            continue

        poly_rings_list: list[list[list[list[float]]]] = []
        if gtype == "Polygon":
            poly_rings_list.append(coords)
        elif gtype == "MultiPolygon":
            for mp in coords:
                if mp:
                    poly_rings_list.append(mp)
        else:
            continue

        props = feat.get("properties") or {}
        raw_id = props.get("ID") or props.get("OBJECTID") or idx
        bldg_id = f"{id_prefix}-{raw_id}"

        block = props.get("BLOCK") or props.get("BLOCK_NUMBER")
        section = props.get("SECTION") or props.get("SECTION_NUMBER")
        division = props.get("DIVISION") or props.get("DIVISION_NAME")
        bldg_name: str | None = None
        if block and section and division:
            bldg_name = f"Block {block}, Section {section}, {str(division).title()}"
        elif props.get("BUILDING_TYPE"):
            bldg_name = str(props["BUILDING_TYPE"]).title()

        raw_h = props.get("HEIGHT") or props.get("height")
        height_m = DEFAULT_BUILDING_HEIGHT_M
        if isinstance(raw_h, (int, float)) and 1.5 <= float(raw_h) <= 400.0:
            height_m = float(raw_h)

        for p_idx, rings in enumerate(poly_rings_list):
            poly = _rings_to_local_polygon(rings, frame)
            if poly is None:
                continue
            dist = 0.0 if poly.contains(origin) else float(poly.distance(origin))
            fid = bldg_id if len(poly_rings_list) == 1 else f"{bldg_id}-{p_idx}"
            candidates.append((fid, poly, height_m, dist, bldg_name))

    return candidates


async def _query_arcgis_geojson(
    url: str,
    lat: float,
    lon: float,
    radius_m: float,
    out_fields: str,
) -> dict[str, Any]:
    """Query an ArcGIS FeatureServer/MapServer endpoint with a WGS84 bounding-box envelope."""
    settings = get_settings()
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    d_lat = max(radius_m, 60.0) / 111_320.0
    d_lon = max(radius_m, 60.0) / (111_320.0 * cos_lat)

    params = {
        "geometry": f"{lon - d_lon},{lat - d_lat},{lon + d_lon},{lat + d_lat}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": out_fields,
        "outSR": "4326",
        "f": "geojson",
    }
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    timeout = min(settings.http_timeout_seconds, 6.0)

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(url, params=params, headers=headers)
        if resp.status_code != 200:
            return {}
        data = resp.json()
        return data if isinstance(data, dict) else {}


async def fetch_au_buildings(
    lat: float,
    lon: float,
    radius_m: float,
    frame: LocalMetricFrame,
    target_building_id: str | None = None,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Fetch authentic Australian state cadastral building footprints around (lat, lon)."""
    settings = get_settings()
    candidates: list[tuple[str, Polygon, float, float, str | None]] = []

    # 1. Australian Capital Territory (ACTmapi ACTGOV_BUILDING_FOOTPRINTS)
    if -35.95 <= lat <= -35.10 and 148.75 <= lon <= 149.45:
        try:
            payload = await _query_arcgis_geojson(
                url=settings.act_buildings_url,
                lat=lat,
                lon=lon,
                radius_m=radius_m,
                out_fields="OBJECTID,ID,BUILDING_TYPE,BLOCK,SECTION,DIVISION",
            )
            candidates = _parse_geojson_buildings(payload, frame, "act-bldg")
        except Exception as exc:
            logger.debug("ACT building footprint lookup failed: %s", exc)

    # 2. Western Australia (SLIP Buildings and Structures)
    elif -35.20 <= lat <= -13.60 and 112.90 <= lon <= 129.05:
        try:
            payload = await _query_arcgis_geojson(
                url=settings.wa_buildings_url,
                lat=lat,
                lon=lon,
                radius_m=radius_m,
                out_fields="*",
            )
            candidates = _parse_geojson_buildings(payload, frame, "wa-bldg")
        except Exception as exc:
            logger.debug("WA building footprint lookup failed: %s", exc)

    target, neighbors = select_primary_dwelling(candidates, target_building_id=target_building_id)
    if target.osm_id != "placeholder-target":
        # Inset cadastral land parcel by residential setback (4m, fallback 2m) to approximate roof zone
        inset = target.polygon.buffer(-4.0)
        if inset.is_empty or inset.area < 40.0:
            inset = target.polygon.buffer(-2.0)
        if not inset.is_empty and inset.area >= 20.0:
            if hasattr(inset, "geoms"):
                subs = [p for p in inset.geoms if isinstance(p, Polygon) and not p.is_empty]
                inset = max(subs, key=lambda p: p.area) if subs else target.polygon
            if isinstance(inset, Polygon) and not inset.is_empty:
                target = OsmBuilding(
                    osm_id=target.osm_id,
                    polygon=inset,
                    height_m=target.height_m,
                    is_target=True,
                    name=target.name,
                )
        return target, neighbors

    # Final Australia-wide fallback (covers VIC, WA, SA, TAS, NT & any unmapped lot)
    # Provides a 14m x 12m starter footprint at (lat, lon) so the user can enter Roof View and refine with Edit Roof.
    if -44.0 <= lat <= -10.0 and 112.0 <= lon <= 154.5:
        starter_poly = Polygon([(-7.0, -6.0), (7.0, -6.0), (7.0, 6.0), (-7.0, 6.0), (-7.0, -6.0)])
        return (
            OsmBuilding(
                osm_id="au-starter-roof",
                polygon=starter_poly,
                height_m=DEFAULT_BUILDING_HEIGHT_M,
                is_target=True,
                name="Editable Roof Footprint",
            ),
            [],
        )

    return target, neighbors


async def fetch_au_cadastral_parcels(
    lat: float,
    lon: float,
    radius_m: float,
    frame: LocalMetricFrame,
    target_building_id: str | None = None,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Last-resort GIS cadastral parcel fallback when no roof-footprint provider has the building."""
    settings = get_settings()
    candidates: list[tuple[str, Polygon, float, float, str | None]] = []

    # ACT Cadastral Blocks
    if -35.95 <= lat <= -35.10 and 148.75 <= lon <= 149.45:
        try:
            blocks_payload = await _query_arcgis_geojson(
                url=settings.act_blocks_url,
                lat=lat,
                lon=lon,
                radius_m=radius_m,
                out_fields="OBJECTID,ID,BLOCK_NUMBER,SECTION_NUMBER,DIVISION_NAME",
            )
            raw_blocks = _parse_geojson_buildings(blocks_payload, frame, "act-block")
            candidates = [c for c in raw_blocks if c[1].area <= 5000.0 and c[4] is not None]
        except Exception as exc:
            logger.debug("ACT cadastral block lookup failed: %s", exc)

    # New South Wales (SIX Maps NSW Cadastre Lots)
    elif -37.55 <= lat <= -28.15 and 140.95 <= lon <= 153.65:
        try:
            payload = await _query_arcgis_geojson(
                url=settings.nsw_parcels_url,
                lat=lat,
                lon=lon,
                radius_m=radius_m,
                out_fields="*",
            )
            raw_lots = _parse_geojson_buildings(payload, frame, "nsw-lot")
            candidates = [c for c in raw_lots if c[1].area <= 5000.0]
        except Exception as exc:
            logger.debug("NSW cadastral parcel lookup failed: %s", exc)

    # Queensland (QLD Spatial LandParcelPropertyFramework)
    elif -29.20 <= lat <= -9.00 and 137.95 <= lon <= 153.60:
        try:
            payload = await _query_arcgis_geojson(
                url=settings.qld_parcels_url,
                lat=lat,
                lon=lon,
                radius_m=radius_m,
                out_fields="*",
            )
            raw_lots = _parse_geojson_buildings(payload, frame, "qld-lot")
            candidates = [c for c in raw_lots if c[1].area <= 5000.0]
        except Exception as exc:
            logger.debug("QLD cadastral parcel lookup failed: %s", exc)

    target, neighbors = select_primary_dwelling(candidates, target_building_id=target_building_id)
    if target.osm_id != "placeholder-target":
        # Inset cadastral land parcel by residential setback (4m, fallback 2m) to approximate roof zone
        inset = target.polygon.buffer(-4.0)
        if inset.is_empty or inset.area < 40.0:
            inset = target.polygon.buffer(-2.0)
        if not inset.is_empty and inset.area >= 20.0:
            if hasattr(inset, "geoms"):
                subs = [p for p in inset.geoms if isinstance(p, Polygon) and not p.is_empty]
                inset = max(subs, key=lambda p: p.area) if subs else target.polygon
            if isinstance(inset, Polygon) and not inset.is_empty:
                target = OsmBuilding(
                    osm_id=target.osm_id,
                    polygon=inset,
                    height_m=target.height_m,
                    is_target=True,
                    name=target.name,
                )
        return target, neighbors

    # Final Australia-wide fallback (covers VIC, WA, SA, TAS, NT & any unmapped lot)
    # Provides a 14m x 12m starter footprint at (lat, lon) so the user can enter Roof View and refine with Edit Roof.
    if -44.0 <= lat <= -10.0 and 112.0 <= lon <= 154.5:
        starter_poly = Polygon([(-7.0, -6.0), (7.0, -6.0), (7.0, 6.0), (-7.0, 6.0), (-7.0, -6.0)])
        return (
            OsmBuilding(
                osm_id="au-starter-roof",
                polygon=starter_poly,
                height_m=DEFAULT_BUILDING_HEIGHT_M,
                is_target=True,
                name="Editable Roof Footprint",
            ),
            [],
        )

    return target, neighbors
