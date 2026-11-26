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
