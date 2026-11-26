"""Automatic DSM elevation and edge thresholding filter for rooftop courtyards & voids.

Detects unmapped interior courtyards, lightwells, and deep depressions from
normalized Digital Surface Models (nDSM) by identifying significant negative
elevation anomalies relative to the roof deck baseline.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Sequence

import numpy as np
from scipy import ndimage
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from app.providers.dsm_provider import LocalElevationGrid
from app.providers.osm_provider import OsmBuilding
from app.services.height_analysis import polygon_grid_mask

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DetectedVoid:
    """Rooftop courtyard or void detected from elevation raster."""

    void_id: str
    polygon: Polygon
    area_m2: float
    depth_m: float
    mean_elevation_m: float


def detect_dsm_voids(
    target_polygon: Polygon,
    grid: LocalElevationGrid,
    min_void_area_m2: float = 6.0,
    void_depth_thresh_m: float = 2.0,
    min_roof_height_m: float = 3.0,
) -> list[DetectedVoid]:
    """Detect interior courtyards and large rooftop voids from elevation grid.

    Parameters
    ----------
    target_polygon : Polygon
        Target building footprint in local metric coordinates.
    grid : LocalElevationGrid
        Local metric elevation grid (containing nDSM = height above ground).
    min_void_area_m2 : float
        Minimum contiguous area (m^2) to be classified as a courtyard/void
        rather than small utility pipes or vents. Defaults to 6.0 m^2.
    void_depth_thresh_m : float
        Minimum elevation drop below roof deck baseline to be considered open space.
        Defaults to 2.0 m.
    min_roof_height_m : float
        Minimum roof height required to evaluate voids (avoids ground-level sheds).

    Returns
    -------
    list[DetectedVoid]
        List of detected void geometries and metadata.
    """
    if target_polygon.is_empty or target_polygon.area < 15.0:
        return []

    # 1. Rasterize target building footprint on the elevation grid
    bldg_mask = polygon_grid_mask(target_polygon, grid)
    if not np.any(bldg_mask):
        return []

    bldg_heights = grid.ndsm[bldg_mask]
    if len(bldg_heights) < 9:
        return []

    # Robust roof deck reference height (85th percentile of building heights)
    deck_height_m = float(np.percentile(bldg_heights, 85))
    if deck_height_m < min_roof_height_m:
        return []

    # 2. Threshold for negative elevation anomaly (depression)
    cutoff_height_m = deck_height_m - void_depth_thresh_m
    depression_mask = bldg_mask & (grid.ndsm < cutoff_height_m)
    if not np.any(depression_mask):
        return []

    # 3. Morphological opening to filter 1-pixel sensor noise and disconnect bridges
    struct = np.ones((3, 3), dtype=bool)
    cleaned_mask = ndimage.binary_opening(depression_mask, structure=struct)
    if not np.any(cleaned_mask):
        return []

    # 4. Connected component labeling
    labeled, num_features = ndimage.label(cleaned_mask, structure=struct)
    if num_features == 0:
        return []

    res = grid.resolution_m
    pixel_area = res * res
    min_pixels = int(round(min_void_area_m2 / pixel_area))

    rows, cols = grid.ndsm.shape
    east_centers = grid.min_east_m + (np.arange(cols) + 0.5) * res
    north_centers = grid.max_north_m - (np.arange(rows) + 0.5) * res

    detected_voids: list[DetectedVoid] = []

    for feat_id in range(1, num_features + 1):
        ys, xs = np.where(labeled == feat_id)
        if len(ys) < min_pixels:
            continue

        # Build contiguous polygon from grid cell bounding boxes
        half = res * 0.5
        cell_boxes = [
            box(
                float(east_centers[x]) - half,
                float(north_centers[y]) - half,
                float(east_centers[x]) + half,
                float(north_centers[y]) + half,
            )
            for y, x in zip(ys, xs, strict=True)
        ]
        merged = unary_union(cell_boxes)

        # Simplify pixel stair-stepping to clean architectural lines
        simplified = merged.simplify(res * 0.45, preserve_topology=True)
        if not simplified.is_valid:
            simplified = simplified.buffer(0)

        # Extract polygons
        poly_candidates: list[Polygon] = []
        if isinstance(simplified, Polygon):
            poly_candidates.append(simplified)
        elif isinstance(simplified, MultiPolygon):
            poly_candidates.extend(
                p for p in simplified.geoms if isinstance(p, Polygon) and not p.is_empty
            )

        for poly in poly_candidates:
            if poly.area < min_void_area_m2:
                continue

            # Must intersect the building polygon interior (not completely outside)
            clipped = poly.intersection(target_polygon)
            if not isinstance(clipped, Polygon) or clipped.area < min_void_area_m2:
                continue

            # Ensure the void is primarily interior (not merely an exterior clipping boundary)
            # A true courtyard is surrounded by building roof. If its centroid or core is inside:
            if not target_polygon.intersects(clipped.centroid):
                continue

            # Compute mean elevation and depth
            void_mask_cell = polygon_grid_mask(clipped, grid)
            if np.any(void_mask_cell):
                mean_z = float(np.mean(grid.ndsm[void_mask_cell]))
            else:
                mean_z = float(np.mean(grid.ndsm[ys, xs]))

            depth_m = max(0.0, round(deck_height_m - mean_z, 2))

            detected_voids.append(
                DetectedVoid(
                    void_id=f"void-{len(detected_voids) + 1}",
                    polygon=clipped,
                    area_m2=round(float(clipped.area), 2),
                    depth_m=depth_m,
                    mean_elevation_m=round(mean_z, 2),
                )
            )

    return detected_voids


def carve_building_voids(
    target: OsmBuilding,
    grid: LocalElevationGrid,
    min_void_area_m2: float = 6.0,
    void_depth_thresh_m: float = 2.0,
) -> tuple[OsmBuilding, list[DetectedVoid]]:
    """Detect rooftop courtyards and punch them through the target building polygon.

    Returns the updated OsmBuilding with carved interior holes and the list of detected voids.
    """
    voids = detect_dsm_voids(
        target_polygon=target.polygon,
        grid=grid,
        min_void_area_m2=min_void_area_m2,
        void_depth_thresh_m=void_depth_thresh_m,
    )

    if not voids:
        return target, []

    # Union all detected void polygons
    void_union = unary_union([v.polygon for v in voids])

    # Boolean difference: Building \ Voids
    carved = target.polygon.difference(void_union)

    # Handle MultiPolygon (e.g., if a void cuts completely through a thin section)
    result_poly: Polygon | None = None
    if isinstance(carved, Polygon) and not carved.is_empty and carved.area >= 4.0:
        result_poly = carved
    elif isinstance(carved, MultiPolygon):
        # Select largest contiguous building mass or union
        sub_polys = [p for p in carved.geoms if isinstance(p, Polygon) and p.area >= 4.0]
        if sub_polys:
            result_poly = max(sub_polys, key=lambda p: p.area)

    if result_poly is not None:
        logger.info(
            "Carved %d void(s) from target building %s (original area: %.1f m^2 -> carved area: %.1f m^2)",
            len(voids),
            target.osm_id,
            target.polygon.area,
            result_poly.area,
        )
        updated_target = OsmBuilding(
            osm_id=target.osm_id,
            polygon=result_poly,
            height_m=target.height_m,
            is_target=target.is_target,
        )
        return updated_target, voids

    return target, voids
