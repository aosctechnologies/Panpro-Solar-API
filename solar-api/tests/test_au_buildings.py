"""Unit tests for Australian building footprints and roof-aligned panel geometry."""

from __future__ import annotations

import math

from shapely import affinity
from shapely.geometry import Polygon

from app.providers.au_building_provider import _parse_geojson_buildings
from app.providers.australian_address_provider import parse_australian_address
from app.providers.geo_utils import LocalMetricFrame
from app.providers.ml_footprint_provider import _find_pmtiles_entry, _zxy_to_tileid
from app.providers.osm_provider import OsmBuilding
from app.services.panel_optimizer import optimize_panel_placement
from app.services.roof_planes import detect_roof_facets
from app.services.shadow_sim import simulate_annual_shadows
from app.services.usable_area import compute_usable_facets


def test_parse_act_l_shaped_building_footprint() -> None:
    """ACT GeoJSON parser extracts Block/Section metadata and local metric L-shape polygon."""
    lat, lon = -35.20950, 149.07621
    frame = LocalMetricFrame.from_lat_lon(lat, lon)
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "ID": 126275,
                    "BLOCK": 1,
                    "SECTION": 29,
                    "DIVISION": "EVATT",
                    "BUILDING_TYPE": "RESIDENTIAL",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [149.07610, -35.20945],
                            [149.07628, -35.20945],
                            [149.07628, -35.20956],
                            [149.07618, -35.20956],
                            [149.07618, -35.20951],
                            [149.07610, -35.20951],
                            [149.07610, -35.20945],
                        ]
                    ],
                },
            }
        ],
    }

    candidates = _parse_geojson_buildings(payload, frame, "act-bldg")
    assert len(candidates) == 1
    fid, poly, height_m, dist, name = candidates[0]
    assert fid == "act-bldg-126275"
    assert name == "Block 1, Section 29, Evatt"
    assert poly.area > 80.0
    assert dist < 5.0
    assert height_m > 0.0


def test_panels_align_to_angled_building_walls() -> None:
    """Panels placed on an angled building without DSM align to the building's wall angle."""
    rect = Polygon([(-7.0, -4.0), (7.0, -4.0), (7.0, 4.0), (-7.0, 4.0)])
    angled = affinity.rotate(rect, 37.0, origin=(0.0, 0.0))
    target = OsmBuilding(osm_id="act-test", polygon=angled, height_m=7.5, is_target=True)

    facets = detect_roof_facets(target, grid=None, lat=-35.21)
    assert len(facets) == 1
    assert facets[0].azimuth_deg != 180.0

    shadows = simulate_annual_shadows(
        lat=-35.21,
        lon=149.07,
        target=target,
        neighbors=[],
        grid=None,
        horizon=None,
        radius_m=55.0,
        resolution_m=0.5,
    )
    usable = compute_usable_facets(facets, shadows, grid=None, setback_m=0.5, min_solar_access=0.55)
    placements = optimize_panel_placement(
        lat=-35.21,
        lon=149.07,
        usable_facets=usable,
        shadows=shadows,
        avg_cloud_cover_pct=35.0,
        panel_width_m=1.134,
        panel_height_m=1.722,
        panel_watts=430,
        system_losses=0.14,
    )
    assert len(placements) == 1
    assert len(placements[0].panels) > 0

    first_panel = placements[0].panels[0].polygon
    coords = list(first_panel.exterior.coords)
    dx = coords[1][0] - coords[0][0]
    dy = coords[1][1] - coords[0][1]
    edge_mod90 = math.degrees(math.atan2(dy, dx)) % 90.0
    assert min(abs(edge_mod90 - 37.0), abs(edge_mod90 - 37.0 - 90.0)) < 1.5


def test_parse_australian_address_all_states() -> None:
    """Australian address parser extracts components across all states and multi-word streets."""
    wa = parse_australian_address("100 St Georges Terrace, Perth WA 6000, Australia")
    assert wa["street_number"] == "100"
    assert wa["street_name"] == "ST GEORGES"
    assert wa["street_type"] == "TERRACE"
    assert wa["suburb"] == "PERTH"
    assert wa["state"] == "WA"
    assert wa["postcode"] == "6000"

    vic = parse_australian_address("120 Collins Street, Melbourne VIC 3000")
    assert vic["street_number"] == "120"
    assert vic["street_name"] == "COLLINS"
    assert vic["state"] == "VIC"
    assert vic["postcode"] == "3000"

    nsw = parse_australian_address("Unit 4, 200A George St, Sydney New South Wales 2000")
    assert nsw["street_number"] == "200A"
    assert nsw["street_name"] == "GEORGE"
    assert nsw["state"] == "NSW"
    assert nsw["postcode"] == "2000"

    act = parse_australian_address("24 Kinkead Street, Evatt ACT 2617, Australia")
    assert act["street_number"] == "24"
    assert act["street_name"] == "KINKEAD"
    assert act["suburb"] == "EVATT"
    assert act["state"] == "ACT"
    assert act["postcode"] == "2617"


def test_pmtiles_hilbert_and_directory_lookup() -> None:
    """PMTiles v3 Hilbert tile ID and binary directory lookup match expected entries."""
    tid = _zxy_to_tileid(14, 14976, 9906)
    assert tid == 288217689

    entries = [
        (288217472, 100, 50, 0),
        (288218000, 200, 60, 5),
    ]
    assert _find_pmtiles_entry(entries, tid) == (288217472, 100, 50, 0)
    assert _find_pmtiles_entry(entries, 288218002) == (288218000, 200, 60, 5)
    assert _find_pmtiles_entry(entries, 288218010) is None


async def test_fetch_osm_buildings_prioritizes_satellite_ml_footprints() -> None:
    """fetch_osm_buildings prioritizes satellite ML footprints to ensure alignment with aerial base maps."""
    from app.providers.osm_provider import fetch_osm_buildings

    lat, lon = -35.20945, 149.07613
    frame = LocalMetricFrame.from_lat_lon(lat, lon)
    target, neighbors = await fetch_osm_buildings(lat, lon, 60.0, frame)

    assert target.osm_id != "placeholder-target"
    # Satellite ML footprint sits over the rooftop centroid (eastbound span > 0m)
    min_x, min_y, max_x, max_y = target.polygon.bounds
    assert max_x > 5.0, "Satellite ML rooftop footprint extends eastward over front roof/driveway"
    assert len(neighbors) > 0
