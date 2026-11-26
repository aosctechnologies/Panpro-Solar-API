"""Building height and surrounding tree canopy analysis from nDSM and OSM footprints."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import label
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from app.providers.dsm_provider import LocalElevationGrid
from app.providers.osm_provider import OsmBuilding
from app.schemas.solar import BuildingHeightSummary, SurroundingObject


@dataclass(frozen=True, slots=True)
class HeightAnalysisResult:
    """Extracted heights for target building, neighbor buildings, and tree clusters."""

    summary: BuildingHeightSummary
    surrounding_objects: list[SurroundingObject]
    tree_mask: NDArray[np.bool_]
    tree_polygons: list[tuple[Polygon, float]]


def polygon_grid_mask(
    poly: BaseGeometry,
    grid: LocalElevationGrid,
) -> NDArray[np.bool_]:
    """Rasterize a local-meter polygon onto the elevation grid."""
    rows, cols = grid.dsm.shape
    east_centers = grid.min_east_m + (np.arange(cols) + 0.5) * grid.resolution_m
    north_centers = grid.max_north_m - (np.arange(rows) + 0.5) * grid.resolution_m
    ee, nn = np.meshgrid(east_centers, north_centers)

    minx, miny, maxx, maxy = poly.bounds
    bbox_mask = (ee >= minx) & (ee <= maxx) & (nn >= miny) & (nn <= maxy)
    mask = np.zeros((rows, cols), dtype=bool)
    if not np.any(bbox_mask):
        return mask

    from shapely import contains_xy

    ys, xs = np.where(bbox_mask)
    inside = contains_xy(poly, ee[ys, xs], nn[ys, xs])
    mask[ys[inside], xs[inside]] = True
    return mask


def analyze_heights(
    target: OsmBuilding,
    neighbors: list[OsmBuilding],
    grid: LocalElevationGrid | None,
) -> HeightAnalysisResult:
    """Analyze target building, neighbor buildings, and tree heights."""
    if grid is None:
        surrounding = [
            SurroundingObject(
                object_id=f"bldg-{b.osm_id}",
                kind="building",
                height_m=round(b.height_m, 2),
                centroid_offset_m=(round(b.polygon.centroid.x, 2), round(b.polygon.centroid.y, 2)),
            )
            for b in neighbors
        ]
        max_b = max((b.height_m for b in neighbors), default=0.0)
        summary = BuildingHeightSummary(
            target_building_height_m=round(target.height_m, 2),
            target_eaves_height_m=round(target.height_m, 2),
            target_roof_peak_m=round(target.height_m, 2),
            surrounding_buildings_count=len(neighbors),
            surrounding_trees_count=0,
            max_neighbor_height_m=round(max_b, 2),
            max_tree_height_m=0.0,
        )
        return HeightAnalysisResult(
            summary=summary,
            surrounding_objects=surrounding,
            tree_mask=np.zeros((1, 1), dtype=bool),
            tree_polygons=[],
        )

    # Target building heights from nDSM
    target_mask = polygon_grid_mask(target.polygon, grid)
    target_vals = grid.ndsm[target_mask]
    if len(target_vals) > 0:
        eaves_h = float(np.percentile(target_vals, 15))
        peak_h = float(np.percentile(target_vals, 98))
        mean_h = float(np.median(target_vals))
    else:
        eaves_h = target.height_m
        peak_h = target.height_m
        mean_h = target.height_m

    all_bldg_mask = target_mask.copy()
    surrounding_objects: list[SurroundingObject] = []
    max_neighbor_h = 0.0

    for b in neighbors:
        b_mask = polygon_grid_mask(b.polygon, grid)
        all_bldg_mask |= b_mask
        b_vals = grid.ndsm[b_mask]
        h_m = float(np.percentile(b_vals, 85)) if len(b_vals) > 0 else b.height_m
        max_neighbor_h = max(max_neighbor_h, h_m)
        surrounding_objects.append(
            SurroundingObject(
                object_id=f"bldg-{b.osm_id}",
                kind="building",
                height_m=round(h_m, 2),
                centroid_offset_m=(round(b.polygon.centroid.x, 2), round(b.polygon.centroid.y, 2)),
            )
        )

    # Trees: elevated pixels (>= 2.0 m) outside all building footprints
    tree_mask = (~all_bldg_mask) & (grid.ndsm >= 2.0)
    labeled, num_features = label(tree_mask)
    tree_polygons: list[tuple[Polygon, float]] = []
    max_tree_h = 0.0
    min_tree_pixels = max(2, int(round(2.0 / (grid.resolution_m**2))))

    for comp_id in range(1, num_features + 1):
        comp_mask = labeled == comp_id
        if int(np.sum(comp_mask)) < min_tree_pixels:
            continue
        ys, xs = np.where(comp_mask)
        east_coords = grid.min_east_m + (xs + 0.5) * grid.resolution_m
        north_coords = grid.max_north_m - (ys + 0.5) * grid.resolution_m
        cx = float(np.mean(east_coords))
        cy = float(np.mean(north_coords))
        tree_h = float(np.percentile(grid.ndsm[comp_mask], 90))
        max_tree_h = max(max_tree_h, tree_h)

        # Approximate canopy footprint via convex hull of pixel centers
        from shapely.geometry import MultiPoint

        hull = MultiPoint(list(zip(east_coords, north_coords, strict=True))).convex_hull.buffer(
            grid.resolution_m * 0.5
        )
        if isinstance(hull, Polygon) and not hull.is_empty:
            tree_polygons.append((hull, tree_h))
            surrounding_objects.append(
                SurroundingObject(
                    object_id=f"tree-{comp_id}",
                    kind="tree",
                    height_m=round(tree_h, 2),
                    centroid_offset_m=(round(cx, 2), round(cy, 2)),
                )
            )

    summary = BuildingHeightSummary(
        target_building_height_m=round(mean_h, 2),
        target_eaves_height_m=round(eaves_h, 2),
        target_roof_peak_m=round(peak_h, 2),
        surrounding_buildings_count=len(neighbors),
        surrounding_trees_count=len(tree_polygons),
        max_neighbor_height_m=round(max_neighbor_h, 2),
        max_tree_height_m=round(max_tree_h, 2),
    )

    return HeightAnalysisResult(
        summary=summary,
        surrounding_objects=surrounding_objects,
        tree_mask=tree_mask,
        tree_polygons=tree_polygons,
    )
