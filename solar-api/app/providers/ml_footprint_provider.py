"""Microsoft Global ML & Overture Maps Building Footprint Provider (PMTiles HTTP Range).

Fetches zoom-14 MVT building tiles from Overture Maps' public `buildings.pmtiles`
archive (incorporating Microsoft Global ML Building Footprints, Google Open Buildings,
and OpenStreetMap) via lightweight HTTP Range requests and projects polygons to local meters.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import math
import re
import struct
import time
from typing import Any

import httpx
import mapbox_vector_tile
from shapely.geometry import Point, Polygon
from shapely.validation import make_valid

from app.core.config import get_settings
from app.providers.geo_utils import LocalMetricFrame
from app.providers.osm_provider import (
    DEFAULT_BUILDING_HEIGHT_M,
    HOME_MATCH_MAX_M,
    METERS_PER_LEVEL,
    OsmBuilding,
)

logger = logging.getLogger(__name__)

OVERTURE_TILE_ZOOM = 14
_CACHE_TTL_SECONDS = 86_400.0
_cached_pmtiles_url: str | None = None
_cached_pmtiles_url_at: float = 0.0
_cached_header: tuple[str, list[tuple[int, int, int, int]], int, int, int, int] | None = None
_leaf_dir_cache: dict[tuple[str, int, int], list[tuple[int, int, int, int]]] = {}


def _lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[float, float]:
    """Convert WGS84 (lon, lat) to fractional slippy-map tile coordinates."""
    n = float(1 << z)
    lat_rad = math.radians(max(-85.05112878, min(85.05112878, lat)))
    x = ((lon + 180.0) / 360.0) * n
    y = ((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0) * n
    return x, y


def _tile_pixel_to_lonlat(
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


def _zxy_to_tileid(z: int, x: int, y: int) -> int:
    """Convert (z, x, y) tile coordinates to a PMTiles v3 Hilbert curve tile ID."""
    acc = sum(1 << (2 * lvl) for lvl in range(z))
    n = 1 << z
    d = 0
    s = n // 2
    while s > 0:
        rx = 1 if (x & s) > 0 else 0
        ry = 1 if (y & s) > 0 else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x = n - 1 - x
                y = n - 1 - y
            x, y = y, x
        s //= 2
    return acc + d


def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    """Decode unsigned LEB128 varint from byte buffer."""
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _parse_pmtiles_dir(raw: bytes) -> list[tuple[int, int, int, int]]:
    """Parse a PMTiles v3 directory into (tile_id, offset, length, run_length) tuples."""
    pos = 0
    n, pos = _read_varint(raw, pos)
    tile_ids: list[int] = []
    last_id = 0
    for _ in range(n):
        delta, pos = _read_varint(raw, pos)
        last_id += delta
        tile_ids.append(last_id)

    run_lens = []
    for _ in range(n):
        rl, pos = _read_varint(raw, pos)
        run_lens.append(rl)

    lengths = []
    for _ in range(n):
        ln, pos = _read_varint(raw, pos)
        lengths.append(ln)

    offsets: list[int] = []
    last_off = 0
    for i in range(n):
        off_val, pos = _read_varint(raw, pos)
        if off_val == 0 and i > 0:
            offsets.append(last_off + lengths[i - 1])
        else:
            offsets.append(off_val - 1)
        last_off = offsets[-1]

    return list(zip(tile_ids, offsets, lengths, run_lens, strict=True))


def _find_pmtiles_entry(
    entries: list[tuple[int, int, int, int]],
    target_id: int,
) -> tuple[int, int, int, int] | None:
    """Binary search a PMTiles directory for target_id."""
    lo, hi = 0, len(entries) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        val = target_id - entries[mid][0]
        if val > 0:
            lo = mid + 1
        elif val < 0:
            hi = mid - 1
        else:
            return entries[mid]
    if hi >= 0:
        tid, off, ln, rl = entries[hi]
        if rl == 0 or (target_id - tid) < rl:
            return tid, off, ln, rl
    return None


async def _resolve_overture_pmtiles_url(client: httpx.AsyncClient) -> str:
    """Resolve and cache the latest Overture Maps buildings PMTiles URL."""
    global _cached_pmtiles_url, _cached_pmtiles_url_at
    now = time.monotonic()
    if _cached_pmtiles_url is not None and (now - _cached_pmtiles_url_at) < _CACHE_TTL_SECONDS:
        return _cached_pmtiles_url

    settings = get_settings()
    fallback = settings.overture_buildings_pmtiles_url
    try:
        resp = await client.get(settings.overture_stac_url)
        if resp.status_code == 200:
            links = resp.json().get("links", [])
            releases: list[str] = []
            for lnk in links:
                if lnk.get("rel") == "child" and isinstance(lnk.get("href"), str):
                    m = re.search(r"/(\d{4}-\d{2}-\d{2}\.\d+)/catalog\.json$", lnk["href"])
                    if m:
                        releases.append(m.group(1))
            if releases:
                latest = sorted(releases)[-1]
                candidate = f"https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/{latest}/buildings.pmtiles"
                head = await client.head(candidate)
                if head.status_code == 200:
                    _cached_pmtiles_url = candidate
                    _cached_pmtiles_url_at = now
                    return candidate
    except Exception as exc:
        logger.debug("Overture STAC release discovery failed, using configured default: %s", exc)

    _cached_pmtiles_url = fallback
    _cached_pmtiles_url_at = now
    return fallback


async def _get_header_and_root(
    client: httpx.AsyncClient,
    url: str,
) -> tuple[list[tuple[int, int, int, int]], int, int, int, int] | None:
    """Fetch and cache the 16KB PMTiles v3 header + root directory."""
    global _cached_header
    if _cached_header is not None and _cached_header[0] == url:
        return _cached_header[1:]

    resp = await client.get(url, headers={"Range": "bytes=0-16383"})
    if resp.status_code not in (200, 206):
        return None
    buf = resp.content
    if len(buf) < 127 or buf[:7] != b"PMTiles":
        return None

    root_off, root_len = struct.unpack("<QQ", buf[8:24])
    leaf_base, _ = struct.unpack("<QQ", buf[40:56])
    tile_base, _ = struct.unpack("<QQ", buf[56:72])
    internal_comp = buf[97]
    tile_comp = buf[98]

    root_raw = buf[root_off : root_off + root_len]
    if internal_comp == 2:
        root_raw = gzip.decompress(root_raw)
    root_entries = _parse_pmtiles_dir(root_raw)
    _cached_header = (url, root_entries, leaf_base, tile_base, internal_comp, tile_comp)
    return root_entries, leaf_base, tile_base, internal_comp, tile_comp


async def _fetch_overture_tile(
    client: httpx.AsyncClient,
    url: str,
    z: int,
    tx: int,
    ty: int,
) -> bytes | None:
    """Fetch a single uncompressed MVT tile payload from Overture PMTiles via HTTP Range."""
    hdr = await _get_header_and_root(client, url)
    if hdr is None:
        return None
    root_entries, leaf_base, tile_base, internal_comp, tile_comp = hdr

    tid = _zxy_to_tileid(z, tx, ty)
    hit = _find_pmtiles_entry(root_entries, tid)
    if hit is None:
        return None

    if hit[3] == 0:
        _, loff, lln, _ = hit
        cache_key = (url, loff, lln)
        leaf_entries = _leaf_dir_cache.get(cache_key)
        if leaf_entries is None:
            r_leaf = await client.get(
                url,
                headers={"Range": f"bytes={leaf_base + loff}-{leaf_base + loff + lln - 1}"},
            )
            if r_leaf.status_code not in (200, 206):
                return None
            lraw = gzip.decompress(r_leaf.content) if internal_comp == 2 else r_leaf.content
            leaf_entries = _parse_pmtiles_dir(lraw)
            if len(_leaf_dir_cache) < 256:
                _leaf_dir_cache[cache_key] = leaf_entries
        hit = _find_pmtiles_entry(leaf_entries, tid)
        if hit is None or hit[3] == 0:
            return None

    _, toff, tln, _ = hit
    r_tile = await client.get(
        url,
        headers={"Range": f"bytes={tile_base + toff}-{tile_base + toff + tln - 1}"},
    )
    if r_tile.status_code not in (200, 206):
        return None
    return gzip.decompress(r_tile.content) if tile_comp == 2 else r_tile.content


def _decode_overture_buildings(
    pbf_bytes: bytes,
    tx: int,
    ty: int,
    z: int,
    frame: LocalMetricFrame,
) -> list[tuple[str, Polygon, float, str | None]]:
    """Decode `building` layer features from an Overture MVT tile into local-meter polygons."""
    decoded: dict[str, Any] = mapbox_vector_tile.decode(
        pbf_bytes,
        default_options={"y_coord_down": True},
    )
    bldg_layer = decoded.get("building")
    if not isinstance(bldg_layer, dict):
        return []

    extent = float(bldg_layer.get("extent", 4096))
    features = bldg_layer.get("features", [])
    out: list[tuple[str, Polygon, float, str | None]] = []

    for idx, feat in enumerate(features):
        geom = feat.get("geometry", {})
        gtype = geom.get("type")
        raw_coords = geom.get("coordinates")
        if not raw_coords:
            continue

        poly_defs: list[list[list[list[float]]]] = []
        if gtype == "Polygon" and len(raw_coords) > 0:
            poly_defs.append(raw_coords)
        elif gtype == "MultiPolygon":
            for mp in raw_coords:
                if mp and len(mp) > 0:
                    poly_defs.append(mp)
        else:
            continue

        props = feat.get("properties", {})
        raw_h = props.get("height")
        raw_floors = props.get("num_floors")
        height_m = DEFAULT_BUILDING_HEIGHT_M
        if isinstance(raw_h, (int, float)) and 1.5 <= float(raw_h) <= 400.0:
            height_m = float(raw_h)
        elif isinstance(raw_floors, (int, float)) and 0.5 <= float(raw_floors) <= 120.0:
            height_m = max(3.0, float(raw_floors) * METERS_PER_LEVEL)

        raw_name = props.get("names") or props.get("name")
        bldg_name: str | None = None
        if isinstance(raw_name, dict):
            primary = raw_name.get("primary")
            bldg_name = str(primary).strip() if primary else None
        elif isinstance(raw_name, str) and raw_name.strip():
            s = raw_name.strip()
            if s.startswith("{"):
                try:
                    parsed_name = json.loads(s)
                    if isinstance(parsed_name, dict) and parsed_name.get("primary"):
                        bldg_name = str(parsed_name["primary"]).strip()
                except Exception:
                    bldg_name = None
            else:
                bldg_name = s

        for p_idx, rings in enumerate(poly_defs):
            if not rings or len(rings[0]) < 3:
                continue

            shell_ll = [
                _tile_pixel_to_lonlat(tx, ty, float(pt[0]), float(pt[1]), extent, z)
                for pt in rings[0]
            ]
            mean_lon = sum(p[0] for p in shell_ll) / len(shell_ll)
            mean_lat = sum(p[1] for p in shell_ll) / len(shell_ll)
            ctx, cty = _lonlat_to_tile(mean_lon, mean_lat, z)
            if int(math.floor(ctx)) != tx or int(math.floor(cty)) != ty:
                continue

            local_shell = [frame.lonlat_to_local(lon, lat) for lon, lat in shell_ll]
            if local_shell[0] != local_shell[-1]:
                local_shell.append(local_shell[0])

            local_holes: list[list[tuple[float, float]]] = []
            for hole_ring in rings[1:]:
                if len(hole_ring) < 3:
                    continue
                hole_ll = [
                    _tile_pixel_to_lonlat(tx, ty, float(pt[0]), float(pt[1]), extent, z)
                    for pt in hole_ring
                ]
                h_local = [frame.lonlat_to_local(lon, lat) for lon, lat in hole_ll]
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
            except Exception:
                continue

            if isinstance(poly, Polygon) and not poly.is_empty and poly.area >= 4.0:
                fid = str(props.get("id") or f"ml-{tx}-{ty}-{idx}-{p_idx}")
                out.append((fid, poly, height_m, bldg_name))

    return out


async def fetch_ml_buildings(
    lat: float,
    lon: float,
    radius_m: float,
    frame: LocalMetricFrame,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Fetch global Microsoft ML + Overture Maps building footprints via HTTP Range PMTiles."""
    settings = get_settings()
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    d_lat = radius_m / 111_320.0
    d_lon = radius_m / (111_320.0 * cos_lat)

    x_min_f, y_max_f = _lonlat_to_tile(lon - d_lon, lat - d_lat, OVERTURE_TILE_ZOOM)
    x_max_f, y_min_f = _lonlat_to_tile(lon + d_lon, lat + d_lat, OVERTURE_TILE_ZOOM)
    tx_min, tx_max = int(math.floor(x_min_f)), int(math.floor(x_max_f))
    ty_min, ty_max = int(math.floor(y_min_f)), int(math.floor(y_max_f))

    tile_coords = [
        (tx, ty)
        for tx in range(tx_min, tx_max + 1)
        for ty in range(ty_min, ty_max + 1)
    ][:4]

    timeout = min(settings.http_timeout_seconds, 8.0)
    raw_buildings: list[tuple[str, Polygon, float, str | None]] = []

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            pmtiles_url = await _resolve_overture_pmtiles_url(client)
            tile_payloads = await asyncio.gather(
                *[
                    _fetch_overture_tile(client, pmtiles_url, OVERTURE_TILE_ZOOM, tx, ty)
                    for tx, ty in tile_coords
                ],
                return_exceptions=True,
            )
            for (tx, ty), payload in zip(tile_coords, tile_payloads, strict=True):
                if isinstance(payload, bytes) and payload:
                    raw_buildings.extend(
                        _decode_overture_buildings(payload, tx, ty, OVERTURE_TILE_ZOOM, frame)
                    )
    except Exception as exc:
        logger.debug("Overture ML building footprint lookup failed: %s", exc)

    origin = Point(0.0, 0.0)
    candidates: list[tuple[str, Polygon, float, float, str | None]] = []
    search_limit_m = max(radius_m, 65.0)

    for fid, poly, height_m, bname in raw_buildings:
        dist = 0.0 if poly.contains(origin) else float(poly.distance(origin))
        if dist <= search_limit_m:
            candidates.append((fid, poly, height_m, dist, bname))

    candidates.sort(key=lambda item: item[3])
    neighbors: list[OsmBuilding] = []

    if candidates and candidates[0][3] <= HOME_MATCH_MAX_M:
        tid, tpoly, th, _, tname = candidates[0]
        target = OsmBuilding(osm_id=tid, polygon=tpoly, height_m=th, is_target=True, name=tname)
        for oid, poly, h, _, oname in candidates[1:]:
            neighbors.append(OsmBuilding(osm_id=oid, polygon=poly, height_m=h, is_target=False, name=oname))
        return target, neighbors

    placeholder = Polygon([(-5.0, -5.0), (5.0, -5.0), (5.0, 5.0), (-5.0, 5.0)])
    target = OsmBuilding(
        osm_id="placeholder-target",
        polygon=placeholder,
        height_m=DEFAULT_BUILDING_HEIGHT_M,
        is_target=True,
    )
    for oid, poly, h, _, oname in candidates:
        neighbors.append(OsmBuilding(osm_id=oid, polygon=poly, height_m=h, is_target=False, name=oname))
    return target, neighbors
