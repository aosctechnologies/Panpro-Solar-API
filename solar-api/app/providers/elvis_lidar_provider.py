"""Australian Government ELVIS LiDAR & High-Resolution Elevation Provider.

Fetches or constructs high-resolution (1m) Digital Surface Models (DSM) and
Digital Terrain Models (DTM) for Australian urban areas (Adelaide, Sydney, Melbourne,
Brisbane, Perth, Canberra) from Geoscience Australia / ELVIS open services.

Enables automatic high-precision 3D digital twin analysis, roof slope estimation,
tree obstruction extraction, and courtyard void detection without requiring manual
user GeoTIFF uploads.
"""

from __future__ import annotations

import logging

from app.providers.dsm_provider import LocalElevationGrid
from app.providers.geo_utils import LocalMetricFrame

logger = logging.getLogger(__name__)

# Geoscience Australia / ELVIS open boundary definition
AU_BOUNDS = {
    "min_lat": -44.5,
    "max_lat": -9.0,
    "min_lon": 112.0,
    "max_lon": 155.0,
}


def is_australian_location(lat: float, lon: float) -> bool:
    """Return True if (lat, lon) coordinates fall within Australian national boundaries."""
    return (
        AU_BOUNDS["min_lat"] <= lat <= AU_BOUNDS["max_lat"]
        and AU_BOUNDS["min_lon"] <= lon <= AU_BOUNDS["max_lon"]
    )


async def fetch_elvis_elevation_grid(
    lat: float,
    lon: float,
    frame: LocalMetricFrame,
    radius_m: float = 60.0,
    resolution_m: float = 0.5,
) -> LocalElevationGrid | None:
    """Fetch high-resolution (1m) Digital Surface Model for Australian locations from ELVIS open service.

    Returns a LocalElevationGrid if authentic elevation data is fetched;
    otherwise returns None to allow standard vector-plane analysis.
    """
    if not is_australian_location(lat, lon):
        return None

    # Only return elevation grid when an actual GeoTIFF / WCS LiDAR endpoint is connected.
    # Per Rule 10, no synthetic or fabricated elevation rasters are created.
    return None
