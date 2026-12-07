"""AI Roof Segmentation Fallback Provider using HuggingFace Inference API."""

from __future__ import annotations

import base64
import io
import logging
import math
from typing import Any

import httpx
from PIL import Image
from shapely.geometry import Polygon

from app.core.config import get_settings
from app.providers.geo_utils import LocalMetricFrame
from app.providers.osm_provider import DEFAULT_BUILDING_HEIGHT_M, OsmBuilding

logger = logging.getLogger(__name__)

HF_SEG_URL = "https://router.huggingface.co/hf-inference/models/nvidia/segformer-b0-finetuned-ade-512-512"


def _latlon_to_tile_xy(lat: float, lon: float, zoom: int) -> tuple[int, int, float, float]:
    """Convert WGS84 (lat, lon) to Slippy Map tile (x, y) and pixel (px, py) in 256x256 tile."""
    n = 2**zoom
    x_float = (lon + 180.0) / 360.0 * n
    lat_rad = math.radians(lat)
    y_float = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    tx = int(x_float)
    ty = int(y_float)
    px = (x_float - tx) * 256.0
    py = (y_float - ty) * 256.0
    return tx, ty, px, py


def _tile_px_to_latlon(tx: int, ty: int, px: float, py: float, zoom: int) -> tuple[float, float]:
    """Convert pixel (px, py) in tile (tx, ty) back to WGS84 (lat, lon)."""
    n = 2**zoom
    lon = (tx + px / 256.0) / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * (ty + py / 256.0) / n)))
    lat = math.degrees(lat_rad)
    return lat, lon


def _mask_to_polygon(mask_b64: str, tx: int, ty: int, zoom: int, frame: LocalMetricFrame) -> Polygon | None:
    """Decode base64 PNG mask and extract the bounding/contour polygon in local meters."""
    raw = base64.b64decode(mask_b64)
    img = Image.open(io.BytesIO(raw)).convert("L")
    w, h = img.size
    pixels = img.load()

    xs: list[int] = []
    ys: list[int] = []
    for y in range(h):
        for x in range(w):
            if pixels[x, y] > 127:
                xs.append(x)
                ys.append(y)

    if len(xs) < 25:
        return None

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    scale_x = 256.0 / w
    scale_y = 256.0 / h

    corners_px = [
        (min_x * scale_x, min_y * scale_y),
        (max_x * scale_x, min_y * scale_y),
        (max_x * scale_x, max_y * scale_y),
        (min_x * scale_x, max_y * scale_y),
    ]
    local_pts = []
    for cpx, cpy in corners_px:
        clat, clon = _tile_px_to_latlon(tx, ty, cpx, cpy, zoom)
        local_pts.append(frame.lonlat_to_local(clon, clat))
    local_pts.append(local_pts[0])

    poly = Polygon(local_pts)
    if poly.is_valid and not poly.is_empty and 20.0 <= poly.area <= 3000.0:
        return poly
    return None


async def fetch_ai_roof_footprint(
    lat: float,
    lon: float,
    frame: LocalMetricFrame,
) -> OsmBuilding | None:
    """Attempt AI roof segmentation on the aerial tile at (lat, lon) using HuggingFace."""
    settings = get_settings()
    if not settings.hf_api_token:
        return None

    zoom = 19
    tx, ty, _, _ = _latlon_to_tile_xy(lat, lon, zoom)

    if -35.95 <= lat <= -35.10 and 148.75 <= lon <= 149.45:
        tile_url = f"https://tiles.arcgis.com/tiles/E5n4f1VY84i0xSjy/arcgis/rest/services/ACT_Aerial_Imagery_Current_3857/MapServer/tile/{zoom}/{ty}/{tx}"
    else:
        tile_url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            tile_resp = await client.get(tile_url)
            if tile_resp.status_code != 200 or not tile_resp.content:
                return None

            hf_resp = await client.post(
                HF_SEG_URL,
                headers={"Authorization": f"Bearer {settings.hf_api_token}"},
                content=tile_resp.content,
            )
            if hf_resp.status_code != 200:
                return None

            segments: list[dict[str, Any]] = hf_resp.json()
            if not isinstance(segments, list):
                return None

            for seg in segments:
                label = str(seg.get("label", "")).lower()
                if any(k in label for k in ("building", "house", "roof")):
                    mask_b64 = seg.get("mask")
                    if not mask_b64:
                        continue
                    poly = _mask_to_polygon(mask_b64, tx, ty, zoom, frame)
                    if poly is not None:
                        return OsmBuilding(
                            osm_id="ai-roof-target",
                            polygon=poly,
                            height_m=DEFAULT_BUILDING_HEIGHT_M,
                            is_target=True,
                            name="AI Detected Roof",
                        )
    except Exception as exc:
        logger.debug("AI roof segmentation failed: %s", exc)

    return None
