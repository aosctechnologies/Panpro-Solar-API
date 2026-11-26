"""OpenFreeMap vector tile (MVT) building footprint provider.

Fetches OpenMapTiles PBF tiles at zoom 14, decodes the `building` layer,
deduplicates across tile buffers by centroid ownership, and projects to local meters.
"""

from __future__ import annotations

import asyncio
import math
import time
from typing import Any

import httpx
import mapbox_vector_tile
from shapely.geometry import Point, Polygon

from app.core.config import get_settings
from app.providers.geo_utils import LocalMetricFrame
from app.providers.osm_provider import (
    DEFAULT_BUILDING_HEIGHT_M,
    HOME_MATCH_MAX_M,
    OsmBuilding,
)

OFM_TILE_ZOOM = 14
TEMPLATE_TTL_SECONDS = 86_400.0
_cached_template: str | None = None
_cached_template_at: float = 0.0


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[float, float]:
    """Convert WGS84 (lon, lat) to fractional slippy-map tile coordinates."""
    n = float(1 << z)
    lat_rad = math.radians(max(-85.05112878, min(85.05112878, lat)))
    x = ((lon + 180.0) / 360.0) * n
    y = ((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0) * n
    return x, y


def tile_pixel_to_lonlat(
    tx: int,
    ty: int,
    px: float,
    py: float,
    extent: float,
    z: int,
) -> tuple[float, float]:
    """Convert tile-local pixel (px, py) with y-down to WGS84 (lon, lat)."""
    n = float(1 << z)
    wx = tx + (px / extent)
    wy = ty + (py / extent)
    lon = (wx / n) * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - (2.0 * wy) / n))))
    return lon, lat


async def _resolve_tile_template(client: httpx.AsyncClient) -> str | None:
    """Resolve and cache the versioned OpenFreeMap tile URL template from TileJSON."""
    global _cached_template, _cached_template_at
    now = time.monotonic()
    if _cached_template is not None and (now - _cached_template_at) < TEMPLATE_TTL_SECONDS:
        return _cached_template

    settings = get_settings()
    resp = await client.get(settings.openfreemap_tilejson_url)
    resp.raise_for_status()
    tj = resp.json()
    tiles = tj.get("tiles")
    if isinstance(tiles, list) and len(tiles) > 0 and isinstance(tiles[0], str):
        tmpl = tiles[0]
        if "{z}" in tmpl and "{x}" in tmpl and "{y}" in tmpl:
            _cached_template = tmpl
            _cached_template_at = now
            return tmpl
    return None


def _decode_tile_buildings(
    pbf_bytes: bytes,
    tx: int,
    ty: int,
    z: int,
    frame: LocalMetricFrame,
) -> list[tuple[str, Polygon, float]]:
    """Decode `building` layer features from one MVT PBF tile into local-meter polygons."""
    decoded: dict[str, Any] = mapbox_vector_tile.decode(
        pbf_bytes,
        default_options={"y_coord_down": True},
    )
    bldg_layer = decoded.get("building")
    if not isinstance(bldg_layer, dict):
        return []

    extent = float(bldg_layer.get("extent", 4096))
    features = bldg_layer.get("features", [])
    out: list[tuple[str, Polygon, float]] = []

    for idx, feat in enumerate(features):
        geom = feat.get("geometry", {})
        gtype = geom.get("type")
        raw_coords = geom.get("coordinates")
        if not raw_coords:
            continue

        # Extract list of polygons, where each polygon is [shell_ring, hole_1, hole_2, ...]
        poly_defs: list[list[list[list[float]]]] = []
        if gtype == "Polygon":
            if raw_coords and len(raw_coords) > 0:
                poly_defs.append(raw_coords)
        elif gtype == "MultiPolygon":
            for poly in raw_coords:
                if poly and len(poly) > 0:
                    poly_defs.append(poly)
        else:
            continue

        props = feat.get("properties", {})
        raw_h = props.get("render_height") or props.get("height")
        height_m = DEFAULT_BUILDING_HEIGHT_M
        if isinstance(raw_h, (int, float)) and 1.5 <= float(raw_h) <= 400.0:
            height_m = float(raw_h)

        for p_idx, rings in enumerate(poly_defs):
            if not rings or len(rings[0]) < 3:
                continue

            shell_ring = rings[0]
            hole_rings = rings[1:]

            # Convert shell to lon/lat
            shell_lonlat = [
                tile_pixel_to_lonlat(tx, ty, float(pt[0]), float(pt[1]), extent, z)
                for pt in shell_ring
            ]
            if len(shell_lonlat) < 3:
                continue

            # Tile ownership: keep only features whose lon/lat centroid falls in (tx, ty)
            mean_lon = sum(p[0] for p in shell_lonlat) / len(shell_lonlat)
            mean_lat = sum(p[1] for p in shell_lonlat) / len(shell_lonlat)
            ctx, cty = lonlat_to_tile(mean_lon, mean_lat, z)
            if int(math.floor(ctx)) != tx or int(math.floor(cty)) != ty:
                continue

            local_shell = [frame.lonlat_to_local(lon, lat) for lon, lat in shell_lonlat]
            if local_shell[0] != local_shell[-1]:
                local_shell.append(local_shell[0])

            # Convert holes to local meters
            local_holes: list[list[tuple[float, float]]] = []
            for hole_ring in hole_rings:
                if len(hole_ring) < 3:
                    continue
                hole_lonlat = [
                    tile_pixel_to_lonlat(tx, ty, float(pt[0]), float(pt[1]), extent, z)
                    for pt in hole_ring
                ]
                h_local = [frame.lonlat_to_local(lon, lat) for lon, lat in hole_lonlat]
                if h_local[0] != h_local[-1]:
                    h_local.append(h_local[0])
                if len(h_local) >= 4:
                    local_holes.append(h_local)

            try:
                poly = Polygon(shell=local_shell, holes=local_holes if local_holes else None)
                if not poly.is_valid:
                    poly = poly.buffer(0)
            except Exception:
                continue

            fid = str(feat.get("id") or f"ofm-{tx}-{ty}-{idx}-{p_idx}")
            if isinstance(poly, Polygon) and not poly.is_empty and poly.area >= 4.0:
                out.append((fid, poly, height_m))
            elif hasattr(poly, "geoms"):
                for sub_idx, sub_p in enumerate(poly.geoms):
                    if isinstance(sub_p, Polygon) and not sub_p.is_empty and sub_p.area >= 4.0:
                        out.append((f"{fid}-{sub_idx}", sub_p, height_m))

    return out


async def fetch_openfreemap_buildings(
    lat: float,
    lon: float,
    radius_m: float,
    frame: LocalMetricFrame,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Fetch building footprints from OpenFreeMap vector tiles around (lat, lon)."""
    settings = get_settings()
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    d_lat = radius_m / 111_320.0
    d_lon = radius_m / (111_320.0 * cos_lat)

    x_min_f, y_max_f = lonlat_to_tile(lon - d_lon, lat - d_lat, OFM_TILE_ZOOM)
    x_max_f, y_min_f = lonlat_to_tile(lon + d_lon, lat + d_lat, OFM_TILE_ZOOM)

    tx_min, tx_max = int(math.floor(x_min_f)), int(math.floor(x_max_f))
    ty_min, ty_max = int(math.floor(y_min_f)), int(math.floor(y_max_f))

    tile_coords = [
        (tx, ty)
        for tx in range(tx_min, tx_max + 1)
        for ty in range(ty_min, ty_max + 1)
    ]

    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    async with httpx.AsyncClient(
        timeout=min(settings.http_timeout_seconds, 10.0),
        headers=headers,
    ) as client:
        tmpl = await _resolve_tile_template(client)
        if tmpl is None:
            raise RuntimeError("Could not resolve OpenFreeMap TileJSON template.")

        async def _get_tile(tx: int, ty: int) -> tuple[int, int, bytes]:
            url = (
                tmpl.replace("{z}", str(OFM_TILE_ZOOM))
                .replace("{x}", str(tx))
                .replace("{y}", str(ty))
            )
            r = await client.get(url)
            r.raise_for_status()
            return tx, ty, r.content

        tile_results = await asyncio.gather(*(_get_tile(tx, ty) for tx, ty in tile_coords))

    origin = Point(0.0, 0.0)
    candidates: list[tuple[str, Polygon, float, float]] = []
    for tx, ty, pbf in tile_results:
        for fid, poly, h in _decode_tile_buildings(pbf, tx, ty, OFM_TILE_ZOOM, frame):
            dist = 0.0 if poly.contains(origin) else float(poly.distance(origin))
            if dist <= radius_m:
                candidates.append((fid, poly, h, dist))

    candidates.sort(key=lambda item: item[3])

    neighbors: list[OsmBuilding] = []
    if candidates and candidates[0][3] <= HOME_MATCH_MAX_M:
        tid, tpoly, th, _ = candidates[0]
        target = OsmBuilding(osm_id=tid, polygon=tpoly, height_m=th, is_target=True)
        for oid, poly, h, _ in candidates[1:]:
            neighbors.append(OsmBuilding(osm_id=oid, polygon=poly, height_m=h, is_target=False))
    else:
        half = 5.0
        placeholder = Polygon([(-half, -half), (half, -half), (half, half), (-half, half)])
        target = OsmBuilding(
            osm_id="placeholder-target",
            polygon=placeholder,
            height_m=DEFAULT_BUILDING_HEIGHT_M,
            is_target=True,
        )
        for oid, poly, h, _ in candidates:
            neighbors.append(OsmBuilding(osm_id=oid, polygon=poly, height_m=h, is_target=False))

    return target, neighbors
