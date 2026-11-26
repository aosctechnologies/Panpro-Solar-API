"""Unit tests for automatic DSM elevation & edge thresholding void detector."""

from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import Point, Polygon

from app.providers.dsm_provider import LocalElevationGrid
from app.providers.osm_provider import OsmBuilding
from app.services.dsm_void_detector import (
    carve_building_voids,
    detect_dsm_voids,
)
from app.services.panel_optimizer import optimize_panel_placement
from app.services.roof_planes import detect_roof_facets
from app.services.shadow_sim import ShadowSimulationResult
from app.services.usable_area import compute_usable_facets


def _create_synthetic_donut_grid(
    res_m: float = 0.5,
    extent_m: float = 25.0,
    roof_h: float = 12.0,
    courtyard_w: float = 10.0,
    courtyard_h: float = 8.0,
) -> tuple[LocalElevationGrid, Polygon, Polygon]:
    """Create a synthetic elevation grid with a 30m x 30m building and a central courtyard."""
    size_px = int(round((extent_m * 2.0) / res_m))
    ndsm = np.zeros((size_px, size_px), dtype=np.float32)

    min_east = -extent_m
    max_north = extent_m

    # Target building outer footprint: 30m x 30m
    bldg_half = 15.0
    target_poly = Polygon(
        [
            (-bldg_half, -bldg_half),
            (bldg_half, -bldg_half),
            (bldg_half, bldg_half),
            (-bldg_half, bldg_half),
        ]
    )

    # Courtyard void in the center: courtyard_w x courtyard_h
    cw_half = courtyard_w * 0.5
    ch_half = courtyard_h * 0.5
    courtyard_poly = Polygon(
        [
            (-cw_half, -ch_half),
            (cw_half, -ch_half),
            (cw_half, ch_half),
            (-cw_half, ch_half),
        ]
    )

    east_coords = min_east + (np.arange(size_px) + 0.5) * res_m
    north_coords = max_north - (np.arange(size_px) + 0.5) * res_m

    for r_idx, ny in enumerate(north_coords):
        for c_idx, ex in enumerate(east_coords):
            pt = Point(ex, ny)
            if target_poly.contains(pt):
                if courtyard_poly.contains(pt):
                    ndsm[r_idx, c_idx] = 0.0  # open courtyard ground level
                else:
                    ndsm[r_idx, c_idx] = roof_h  # roof deck

    grid = LocalElevationGrid(
        dsm=ndsm,
        dtm=np.zeros_like(ndsm),
        ndsm=ndsm,
        resolution_m=res_m,
        min_east_m=min_east,
        max_north_m=max_north,
    )
    return grid, target_poly, courtyard_poly


def test_detect_dsm_voids_synthetic_courtyard():
    """Verify that detect_dsm_voids identifies the central open courtyard."""
    grid, target_poly, expected_courtyard = _create_synthetic_donut_grid(
        courtyard_w=10.0,
        courtyard_h=8.0,
    )
    voids = detect_dsm_voids(target_poly, grid, min_void_area_m2=6.0, void_depth_thresh_m=2.0)

    assert len(voids) == 1, f"Expected 1 void, found {len(voids)}"
    void = voids[0]
    expected_area = 10.0 * 8.0  # 80.0 m^2
    assert abs(void.area_m2 - expected_area) < 5.0, f"Void area {void.area_m2} != {expected_area}"
    assert void.depth_m >= 10.0, f"Expected depth >= 10m, got {void.depth_m}"


def test_carve_building_voids_donut_creation():
    """Verify that carve_building_voids creates an interior ring in the OsmBuilding polygon."""
    grid, target_poly, _ = _create_synthetic_donut_grid(courtyard_w=10.0, courtyard_h=8.0)
    target = OsmBuilding(
        osm_id="synthetic-101",
        polygon=target_poly,
        height_m=12.0,
        is_target=True,
    )

    carved_target, voids = carve_building_voids(target, grid)

    assert len(voids) == 1
    assert len(carved_target.polygon.interiors) == 1, "Carved polygon should have 1 interior ring (hole)"
    assert carved_target.polygon.area < target_poly.area
    # Original: 900 m^2, Courtyard: ~80 m^2 -> Remaining: ~820 m^2
    assert 800.0 <= carved_target.polygon.area <= 830.0


def test_solid_flat_roof_no_voids():
    """Verify that a solid flat roof without courtyards yields zero voids."""
    grid, target_poly, _ = _create_synthetic_donut_grid(courtyard_w=0.0, courtyard_h=0.0)
    # Set all building cells to solid 12.0m height
    bldg_half = 15.0
    east_coords = grid.min_east_m + (np.arange(grid.width_px) + 0.5) * grid.resolution_m
    north_coords = grid.max_north_m - (np.arange(grid.height_px) + 0.5) * grid.resolution_m
    for r_idx, ny in enumerate(north_coords):
        for c_idx, ex in enumerate(east_coords):
            if -bldg_half <= ex <= bldg_half and -bldg_half <= ny <= bldg_half:
                grid.ndsm[r_idx, c_idx] = 12.0

    voids = detect_dsm_voids(target_poly, grid)
    assert len(voids) == 0


def test_panel_packing_avoids_detected_dsm_courtyard():
    """Verify end-to-end that panels are packed around the detected courtyard, never inside it."""
    grid, target_poly, expected_courtyard = _create_synthetic_donut_grid(
        courtyard_w=10.0,
        courtyard_h=8.0,
    )
    target = OsmBuilding(
        osm_id="synthetic-102",
        polygon=target_poly,
        height_m=12.0,
        is_target=True,
    )

    # 1. Carve void
    carved_target, _ = carve_building_voids(target, grid)

    # 2. Detect facets
    facets = detect_roof_facets(carved_target, grid)
    assert len(facets) >= 1

    # 3. Dummy 100% solar access shadows
    sa_grid = np.ones_like(grid.dsm) * 0.95
    shadows = ShadowSimulationResult(
        solar_access_grid=sa_grid,
        resolution_m=grid.resolution_m,
        min_east_m=grid.min_east_m,
        max_north_m=grid.max_north_m,
    )

    # 4. Usable area calculation
    usable_facets = compute_usable_facets(
        facets=facets,
        shadows=shadows,
        grid=grid,
        setback_m=0.5,
        min_solar_access=0.5,
    )

    # 5. Panel optimization
    placements = optimize_panel_placement(
        lat=-34.92878,
        lon=138.59113,
        usable_facets=usable_facets,
        shadows=shadows,
        avg_cloud_cover_pct=20.0,
        panel_width_m=1.134,
        panel_height_m=1.722,
        panel_watts=430,
        system_losses=0.14,
    )

    all_panels = [p for pl in placements for p in pl.panels]
    assert len(all_panels) > 0, "Panels should be placed on the roof perimeter"

    # Verify zero panels intersect the courtyard
    panels_in_courtyard = 0
    for p in all_panels:
        if expected_courtyard.intersects(p.polygon):
            panels_in_courtyard += 1

    assert panels_in_courtyard == 0, f"Found {panels_in_courtyard} panels inside the courtyard void!"
