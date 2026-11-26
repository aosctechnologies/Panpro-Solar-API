"""DSM/DTM GeoTIFF upload validation and local metric grid extraction."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from numpy.typing import NDArray
from pyproj import CRS, Transformer
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

from app.core.config import get_settings
from app.providers.geo_utils import LocalMetricFrame

TIFF_MAGIC_HEADERS = (
    b"II*\x00",  # Little-endian classic TIFF
    b"MM\x00*",  # Big-endian classic TIFF
    b"II+\x00",  # Little-endian BigTIFF
    b"MM\x00+",  # Big-endian BigTIFF
)


class InvalidRasterError(ValueError):
    """Raised when an uploaded raster fails validation or bounds checks."""


@dataclass(frozen=True, slots=True)
class LocalElevationGrid:
    """Metric DSM (and optional DTM / nDSM) grid centered on (0, 0) in local UTM meters."""

    dsm: NDArray[np.float32]
    dtm: NDArray[np.float32]
    ndsm: NDArray[np.float32]
    resolution_m: float
    min_east_m: float
    max_north_m: float

    @property
    def height_px(self) -> int:
        return int(self.dsm.shape[0])

    @property
    def width_px(self) -> int:
        return int(self.dsm.shape[1])


def validate_tiff_magic(header: bytes) -> bool:
    """Check GeoTIFF magic bytes."""
    return len(header) >= 4 and header[:4] in TIFF_MAGIC_HEADERS


def save_uploaded_raster(content: bytes, original_filename: str) -> dict[str, object]:
    """Validate and persist an uploaded GeoTIFF using a randomized UUID filename."""
    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) == 0:
        raise InvalidRasterError("Uploaded file is empty.")
    if len(content) > max_bytes:
        raise InvalidRasterError(f"File exceeds {settings.max_upload_mb} MB limit.")
    if not validate_tiff_magic(content[:8]):
        raise InvalidRasterError("Invalid GeoTIFF header: magic bytes do not match TIFF/BigTIFF.")

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    raster_id = uuid.uuid4().hex
    safe_path = (settings.upload_dir / f"{raster_id}.tif").resolve()
    if settings.upload_dir.resolve() not in safe_path.parents:
        raise InvalidRasterError("Invalid upload target path.")

    safe_path.write_bytes(content)

    try:
        with rasterio.open(safe_path) as src:
            if src.crs is None:
                raise InvalidRasterError("GeoTIFF has no CRS defined.")
            wgs84 = CRS.from_epsg(4326)
            transformer = Transformer.from_crs(src.crs, wgs84, always_xy=True)
            b = src.bounds
            west, south = transformer.transform(b.left, b.bottom)
            east, north = transformer.transform(b.right, b.top)
            res_x, res_y = src.res
            crs_str = src.crs.to_string()
    except InvalidRasterError:
        safe_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        safe_path.unlink(missing_ok=True)
        raise InvalidRasterError(f"Could not parse GeoTIFF: {exc}") from exc

    return {
        "raster_id": raster_id,
        "filename": Path(original_filename).name,
        "crs": crs_str,
        "bounds_wgs84": [float(west), float(south), float(east), float(north)],
        "resolution_m": (float(abs(res_x)), float(abs(res_y))),
        "size_bytes": len(content),
    }


def resolve_raster_path(raster_id: str) -> Path:
    """Safely resolve a stored raster ID to its local file path."""
    if not raster_id.isalnum() or len(raster_id) > 64:
        raise InvalidRasterError("Invalid raster_id format.")
    settings = get_settings()
    candidate = (settings.upload_dir / f"{raster_id}.tif").resolve()
    if settings.upload_dir.resolve() not in candidate.parents or not candidate.is_file():
        raise InvalidRasterError(f"Raster '{raster_id}' not found.")
    return candidate


def _reproject_to_local_grid(
    raster_path: Path,
    frame: LocalMetricFrame,
    radius_m: float,
    resolution_m: float,
) -> NDArray[np.float32]:
    """Reproject a GeoTIFF window onto a local metric UTM grid centered on origin."""
    size_px = int(round((2.0 * radius_m) / resolution_m))
    min_utm_x = frame.origin_x - radius_m
    max_utm_y = frame.origin_y + radius_m
    dst_transform = from_origin(min_utm_x, max_utm_y, resolution_m, resolution_m)
    dst = np.full((size_px, size_px), np.nan, dtype=np.float32)

    with rasterio.open(raster_path) as src:
        if src.crs is None:
            raise InvalidRasterError(f"Raster '{raster_path.name}' has no CRS.")
        src_nodata = src.nodata
        reproject(
            source=rasterio.band(src, 1),
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src_nodata,
            dst_transform=dst_transform,
            dst_crs=frame.utm_crs,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    return dst


def load_elevation_grid(
    dsm_id: str,
    dtm_id: str | None,
    frame: LocalMetricFrame,
    radius_m: float,
    resolution_m: float,
) -> LocalElevationGrid:
    """Load DSM (and optional DTM) into a normalized local metric elevation grid."""
    dsm_path = resolve_raster_path(dsm_id)
    dsm = _reproject_to_local_grid(dsm_path, frame, radius_m, resolution_m)

    if np.all(np.isnan(dsm)):
        raise InvalidRasterError("Target coordinate falls outside the uploaded DSM coverage.")

    if dtm_id is not None:
        dtm_path = resolve_raster_path(dtm_id)
        dtm = _reproject_to_local_grid(dtm_path, frame, radius_m, resolution_m)
        # Fill any missing DTM cells with minimum valid DSM ground estimate
        valid_dtm = dtm[~np.isnan(dtm)]
        fallback_ground = float(np.percentile(valid_dtm, 5)) if len(valid_dtm) > 0 else 0.0
        dtm = np.where(np.isnan(dtm), fallback_ground, dtm)
    else:
        # Estimate bare ground from lowest 10th percentile of DSM when no DTM is supplied
        valid_dsm = dsm[~np.isnan(dsm)]
        ground_est = float(np.percentile(valid_dsm, 10)) if len(valid_dsm) > 0 else 0.0
        dtm = np.full_like(dsm, ground_est, dtype=np.float32)

    dsm_filled = np.where(np.isnan(dsm), dtm, dsm)
    ndsm = np.maximum(0.0, dsm_filled - dtm).astype(np.float32)

    return LocalElevationGrid(
        dsm=dsm_filled.astype(np.float32),
        dtm=dtm.astype(np.float32),
        ndsm=ndsm,
        resolution_m=resolution_m,
        min_east_m=-radius_m,
        max_north_m=radius_m,
    )
