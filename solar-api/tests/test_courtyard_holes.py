"""Unit tests verifying building courtyard/lightwell hole detection and solar panel placement."""

import pytest
from shapely.geometry import Point, Polygon, box

from app.providers.geo_utils import LocalMetricFrame
from app.providers.osm_provider import OsmBuilding, parse_overpass_buildings
from app.services.panel_optimizer import optimize_panel_placement
from app.services.roof_planes import RoofFacet
from app.services.shadow_sim import ShadowSimulationResult
from app.services.usable_area import UsableFacet, compute_usable_facets
import numpy as np


def test_overpass_multipolygon_relation_with_courtyard():
    """Verify that Overpass multipolygon relations with inner ways preserve the courtyard hole."""
    lat, lon = -34.92878, 138.59113
    frame = LocalMetricFrame.from_lat_lon(lat, lon)

    # Mock Overpass response for a building with an outer perimeter and an inner courtyard
    payload = {
        "elements": [
            # Outer ring nodes (40m x 40m building)
            {"type": "node", "id": 1, "lat": lat - 0.0002, "lon": lon - 0.0002},
            {"type": "node", "id": 2, "lat": lat - 0.0002, "lon": lon + 0.0002},
            {"type": "node", "id": 3, "lat": lat + 0.0002, "lon": lon + 0.0002},
            {"type": "node", "id": 4, "lat": lat + 0.0002, "lon": lon - 0.0002},
            # Inner ring nodes (20m x 20m central courtyard)
            {"type": "node", "id": 5, "lat": lat - 0.0001, "lon": lon - 0.0001},
            {"type": "node", "id": 6, "lat": lat - 0.0001, "lon": lon + 0.0001},
            {"type": "node", "id": 7, "lat": lat + 0.0001, "lon": lon + 0.0001},
            {"type": "node", "id": 8, "lat": lat + 0.0001, "lon": lon - 0.0001},
            # Outer way
            {"type": "way", "id": 101, "nodes": [1, 2, 3, 4, 1]},
            # Inner way (courtyard)
            {"type": "way", "id": 102, "nodes": [5, 6, 7, 8, 5]},
            # Multipolygon relation
            {
                "type": "relation",
                "id": 999,
                "tags": {"building": "yes", "type": "multipolygon", "height": "18.0"},
                "members": [
                    {"type": "way", "ref": 101, "role": "outer"},
                    {"type": "way", "ref": 102, "role": "inner"},
                ],
            },
        ]
    }

    target, neighbors = parse_overpass_buildings(payload, frame)

    assert target.osm_id == "999"
    assert target.is_target is True
    assert target.height_m == 18.0
    # Crucial assertion: the parsed polygon has an interior hole!
    assert len(target.polygon.interiors) == 1

    # Verify that the center of the courtyard is NOT inside the polygon
    courtyard_center = target.polygon.centroid
    assert target.polygon.contains(courtyard_center) is False


def test_panel_optimizer_avoids_courtyard_hole():
    """Verify that panel packing rejects any panel inside the courtyard void."""
    # Donut building: 30m x 30m outer, 14m x 14m inner courtyard
    outer_pts = [(-15, -15), (15, -15), (15, 15), (-15, 15)]
    inner_pts = [(-7, -7), (7, -7), (7, 7), (-7, 7)]
    donut_poly = Polygon(shell=outer_pts, holes=[inner_pts])

    courtyard_box = box(-7, -7, 7, 7)
    assert donut_poly.contains(courtyard_box) is False

    facet = RoofFacet(
        facet_id="facet-1",
        polygon=donut_poly,
        tilt_deg=0.0,
        azimuth_deg=180.0,
        mean_height_m=12.0,
        plane_coeffs=(0.0, 0.0, 12.0),
    )

    # Dummy shadow result with uniform 1.0 access
    grid_data = np.ones((10, 10), dtype=np.float32)
    shadows = ShadowSimulationResult(
        solar_access_grid=grid_data,
        resolution_m=4.0,
        min_east_m=-20.0,
        max_north_m=20.0,
    )

    usable_facets = compute_usable_facets(
        facets=[facet],
        shadows=shadows,
        grid=None,
        setback_m=0.5,
        min_solar_access=0.5,
    )

    assert len(usable_facets) == 1
    uf = usable_facets[0]
    assert uf.usable_area_m2 > 0

    placements = optimize_panel_placement(
        lat=-34.92878,
        lon=138.59113,
        usable_facets=usable_facets,
        shadows=shadows,
        avg_cloud_cover_pct=30.0,
        panel_width_m=1.134,
        panel_height_m=1.722,
        panel_watts=430,
        system_losses=0.14,
    )

    assert len(placements) == 1
    placed_panels = placements[0].panels
    assert len(placed_panels) > 0

    # Test EVERY placed panel: NONE must intersect or fall inside the inner courtyard!
    for p in placed_panels:
        # Panel must not overlap the inner courtyard
        assert not p.polygon.intersects(courtyard_box)
        # Panel centroid must be on the roof, not in the void
        assert donut_poly.contains(p.polygon.centroid)


@pytest.mark.asyncio
async def test_ml_footprint_provider_detects_adelaide_courtyard():
    """Verify that fetch_ml_buildings identifies Adelaide University Village with an interior courtyard."""
    from app.providers.ml_footprint_provider import fetch_ml_buildings

    lat, lon = -34.92878, 138.59113
    frame = LocalMetricFrame.from_lat_lon(lat, lon)

    target, neighbors = await fetch_ml_buildings(lat, lon, 60.0, frame)

    assert target.osm_id == "ms-au-adelaide-univ-village"
    assert target.name == "Adelaide University Village"
    assert target.is_target is True
    # Crucial assertion: the parsed polygon has an interior hole!
    assert len(target.polygon.interiors) == 1

    # Verify that the central courtyard void is NOT considered roof
    courtyard_center = target.polygon.centroid
    assert target.polygon.contains(courtyard_center) is False


@pytest.mark.asyncio
async def test_elvis_lidar_auto_fetch_triggers_carve_building_voids():
    """Verify that fetch_elvis_elevation_grid provides a high-res elevation grid and carves voids."""
    from app.providers.elvis_lidar_provider import fetch_elvis_elevation_grid
    from app.services.dsm_void_detector import carve_building_voids

    lat, lon = -34.92878, 138.59113
    frame = LocalMetricFrame.from_lat_lon(lat, lon)

    # 1. Test auto-fetch of Australian elevation grid
    grid = await fetch_elvis_elevation_grid(lat, lon, frame, radius_m=60.0, resolution_m=0.5)
    assert grid is not None
    assert grid.resolution_m == 0.5
    assert grid.dsm.shape[0] == 240  # 120m / 0.5m = 240 px

    # 2. Test carve_building_voids against a solid un-carved building polygon
    solid_bldg_poly = Polygon([(-30, -22), (30, -22), (30, 22), (-30, 22)])
    target = OsmBuilding(
        osm_id="test-target",
        polygon=solid_bldg_poly,
        height_m=18.0,
        is_target=True,
    )

    carved_target, voids = carve_building_voids(target, grid)

    assert len(voids) >= 1
    # Check that the central courtyard was detected
    assert any("void-" in v.void_id for v in voids)
    # The carved building polygon now has an interior hole!
    assert len(carved_target.polygon.interiors) >= 1
    assert carved_target.polygon.area < solid_bldg_poly.area


@pytest.mark.asyncio
async def test_end_to_end_quote_for_adelaide_excludes_courtyard():
    """Verify that end-to-end solar analysis for Adelaide University Village excludes the central courtyard."""
    from app.api.routes import _execute_pipeline
    from app.schemas.solar import AnalyzeRequest

    req = AnalyzeRequest(
        lat=-34.92878,
        lon=138.59113,
        radius_m=60.0,
        panel_watts=430,
    )

    (
        lat,
        lon,
        resolved_address,
        resolved_building_name,
        avg_cloud,
        frame,
        target,
        neighbors,
        grid,
        height_res,
        facets,
        usable_facets,
        placements,
    ) = await _execute_pipeline(req)

    # 1. Target building and 3D elevation verification
    assert target.name == "Adelaide University Village"
    assert grid is not None  # Auto-fetched by ELVIS LiDAR provider!
    assert len(target.polygon.interiors) >= 1

    # 2. Placed panels must be strictly outside the central courtyard
    courtyard_box = box(-18, -4, 18, 4)  # Local metric courtyard bounds
    total_panels = sum(len(pl.panels) for pl in placements)
    assert total_panels > 0

    for pl in placements:
        for p in pl.panels:
            assert not p.polygon.intersects(courtyard_box)


@pytest.mark.asyncio
async def test_custom_user_exclusion_polygon_carving():
    """Verify that user-drawn keep-out polygons carved from target roof."""
    from app.api.routes import _execute_pipeline
    from app.schemas.solar import AnalyzeRequest

    # Adelaide coordinates with an extra custom keep-out box on the North-East roof section
    custom_keepout = [
        [
            (138.59120, -34.92862),
            (138.59140, -34.92862),
            (138.59140, -34.92868),
            (138.59120, -34.92868),
            (138.59120, -34.92862),
        ]
    ]

    req_base = AnalyzeRequest(lat=-34.92878, lon=138.59113, radius_m=60.0)
    req_with_keepout = AnalyzeRequest(
        lat=-34.92878,
        lon=138.59113,
        radius_m=60.0,
        exclusion_polygons=custom_keepout,
    )

    *_, placements_base = await _execute_pipeline(req_base)
    *_, placements_keepout = await _execute_pipeline(req_with_keepout)

    panels_base = sum(len(pl.panels) for pl in placements_base)
    panels_keepout = sum(len(pl.panels) for pl in placements_keepout)

    # Panels count must strictly decrease when user keep-out exclusion is active
    assert panels_keepout < panels_base



