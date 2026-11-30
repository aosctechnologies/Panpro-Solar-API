"""Unit and integration tests for the Solar Analysis & Panel Placement API."""

from __future__ import annotations

import io
import math
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from pyproj import CRS
from rasterio.transform import from_origin
from shapely.geometry import Polygon

from app.core.config import get_settings
from app.core.solar_math import (
    compute_irradiance_wm2,
    estimate_annual_poa_kwh_per_kwp,
    get_sun_position,
)
from app.main import app
from app.providers.geo_utils import LocalMetricFrame
from app.providers.geocoding_provider import GeocodedLocation
from app.providers.osm_provider import OsmBuilding
from app.providers.weather_provider import HorizonProfile


def _create_synthetic_dsm_bytes(lat: float, lon: float) -> bytes:
    """Create an in-memory GeoTIFF DSM with:
    - Target building (12m x 10m centered at origin) with a ~25 deg south-facing pitched roof
    - Neighbor tall building to the south-west (casting shadows)
    - Tree cluster to the east
    """
    frame = LocalMetricFrame.from_lat_lon(lat, lon)
    res = 0.5
    radius = 40.0
    size = int((2.0 * radius) / res)

    dsm = np.zeros((size, size), dtype=np.float32)
    east = -radius + (np.arange(size) + 0.5) * res
    north = radius - (np.arange(size) + 0.5) * res
    ee, nn = np.meshgrid(east, north)

    # Target building: -6 <= east <= 6, -5 <= north <= 5
    # South-facing slope: z = 8.0 + 0.45 * north (tilt = atan(0.45) ~= 24.2 deg, az ~= 180 deg)
    target_mask = (np.abs(ee) <= 6.0) & (np.abs(nn) <= 5.0)
    dsm[target_mask] = 8.0 + 0.45 * nn[target_mask]

    # Neighbor building to the south-west (-18 <= east <= -10, -18 <= north <= -8, height 18m)
    neighbor_mask = (ee >= -18.0) & (ee <= -10.0) & (nn >= -18.0) & (nn <= -8.0)
    dsm[neighbor_mask] = 18.0

    # Tree cluster to the east (14 <= east <= 20, -3 <= north <= 3, height 12m)
    tree_mask = ((ee - 17.0) ** 2 + (nn - 0.0) ** 2) <= 3.5**2
    dsm[tree_mask] = 12.0

    min_x = frame.origin_x - radius
    max_y = frame.origin_y + radius
    transform = from_origin(min_x, max_y, res, res)

    buf = io.BytesIO()
    with rasterio.open(
        buf,
        "w",
        driver="GTiff",
        height=size,
        width=size,
        count=1,
        dtype="float32",
        crs=CRS.from_epsg(frame.utm_crs.to_epsg()),
        transform=transform,
    ) as dst:
        dst.write(dsm, 1)
    return buf.getvalue()


def test_solar_math_noon_sun_and_irradiance() -> None:
    """Verify sun altitude/azimuth and irradiance at solar noon vs night."""
    # Summer solstice near solar noon at 48.85N, 2.35E
    noon = datetime(2026, 6, 21, 12, 0, tzinfo=UTC)
    sun_noon = get_sun_position(noon, 48.85, 2.35)
    assert 60.0 < sun_noon.altitude < 66.0
    assert 165.0 < sun_noon.azimuth < 195.0

    ghi_clear = compute_irradiance_wm2(noon, 48.85, 2.35, cloud_cover_pct=0.0)
    ghi_cloudy = compute_irradiance_wm2(noon, 48.85, 2.35, cloud_cover_pct=80.0)
    assert ghi_clear > 800.0
    assert 0.0 < ghi_cloudy < ghi_clear

    midnight = datetime(2026, 6, 21, 0, 0, tzinfo=UTC)
    assert compute_irradiance_wm2(midnight, 48.85, 2.35, 0.0) == 0.0

    yield_kwh = estimate_annual_poa_kwh_per_kwp(48.85, 2.35, tilt_deg=25.0, azimuth_deg=180.0)
    assert 800.0 < yield_kwh < 2000.0


def test_health_and_invalid_upload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify /health and rejection of non-TIFF uploads."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    bad_upload = client.post(
        "/v1/solar/upload-dsm",
        files={"file": ("bad.tif", b"not-a-tiff-file", "image/tiff")},
    )
    assert bad_upload.status_code == 400
    assert bad_upload.json()["success"] is False
    assert bad_upload.json()["error"]["code"] == "INVALID_RASTER"


def test_full_dsm_pipeline_and_glb_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End-to-end test with synthetic pitched-roof DSM, neighbor building, and tree."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()

    lat, lon = 48.8566, 2.3522
    dsm_bytes = _create_synthetic_dsm_bytes(lat, lon)
    client = TestClient(app)

    up_resp = client.post(
        "/v1/solar/upload-dsm",
        files={"file": ("site_dsm.tif", dsm_bytes, "image/tiff")},
    )
    assert up_resp.status_code == 201
    dsm_id = up_resp.json()["data"]["raster_id"]

    target = OsmBuilding(
        osm_id="target-1",
        polygon=Polygon([(-6, -5), (6, -5), (6, 5), (-6, 5)]),
        height_m=8.0,
        is_target=True,
    )
    neighbor = OsmBuilding(
        osm_id="neighbor-1",
        polygon=Polygon([(-18, -18), (-10, -18), (-10, -8), (-18, -8)]),
        height_m=18.0,
        is_target=False,
    )
    flat_horizon = HorizonProfile(step_deg=15.0, angles_deg=np.zeros(24, dtype=np.float64))

    with (
        patch(
            "app.services.pipeline_runner.fetch_osm_buildings",
            new=AsyncMock(return_value=(target, [neighbor])),
        ),
        patch("app.services.pipeline_runner.fetch_average_cloud_cover", new=AsyncMock(return_value=30.0)),
        patch("app.services.pipeline_runner.fetch_terrain_horizon", new=AsyncMock(return_value=flat_horizon)),
    ):
        resp = client.post(
            "/v1/solar/analyze",
            json={"lat": lat, "lon": lon, "dsm_id": dsm_id, "radius_m": 35.0},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        data = body["data"]

        assert data["data_mode"] == "dsm"
        assert data["building_heights"]["surrounding_buildings_count"] == 1
        assert data["building_heights"]["surrounding_trees_count"] >= 1
        assert data["building_heights"]["max_neighbor_height_m"] >= 17.5
        assert data["building_heights"]["max_tree_height_m"] >= 11.0

        # Verify roof slope (~24.2 deg) & orientation (~180 deg south-facing)
        assert len(data["roof_facets"]) >= 1
        main_facet = data["roof_facets"][0]
        expected_tilt = math.degrees(math.atan(0.45))
        assert abs(main_facet["tilt_deg"] - expected_tilt) < 2.5
        assert 170.0 <= main_facet["azimuth_deg"] <= 190.0

        # Verify usable area & placed panels
        assert data["placement"]["total_usable_area_m2"] > 0.0
        assert data["placement"]["total_panels"] > 0
        assert data["placement"]["estimated_annual_kwh"] > 0.0
        assert len(data["geojson"]["panels"]["features"]) == data["placement"]["total_panels"]
        assert len(data["geojson"]["trees"]["features"]) >= 1

        # Verify 3D .glb export
        glb_resp = client.post(
            "/v1/solar/mesh.glb",
            json={"lat": lat, "lon": lon, "dsm_id": dsm_id, "radius_m": 35.0},
        )
        assert glb_resp.status_code == 200
        assert glb_resp.content[:4] == b"glTF"


def test_osm_fallback_mode() -> None:
    """Verify graceful OSM fallback when no DSM is provided."""
    lat, lon = 48.8566, 2.3522
    target = OsmBuilding(
        osm_id="target-osm",
        polygon=Polygon([(-6, -5), (6, -5), (6, 5), (-6, 5)]),
        height_m=9.0,
        is_target=True,
    )
    flat_horizon = HorizonProfile(step_deg=15.0, angles_deg=np.zeros(24, dtype=np.float64))

    client = TestClient(app)
    with (
        patch(
            "app.services.pipeline_runner.fetch_osm_buildings",
            new=AsyncMock(return_value=(target, [])),
        ),
        patch("app.services.pipeline_runner.fetch_average_cloud_cover", new=AsyncMock(return_value=35.0)),
        patch("app.services.pipeline_runner.fetch_terrain_horizon", new=AsyncMock(return_value=flat_horizon)),
    ):
        resp = client.post("/v1/solar/analyze", json={"lat": lat, "lon": lon, "radius_m": 35.0})
        assert resp.status_code == 200
        body = resp.json()
        assert body["data"]["data_mode"] == "osm_fallback"
        assert body["data"]["placement"]["total_panels"] > 0


def test_address_geocoding_and_get_endpoint() -> None:
    """Verify home address geocoding on both POST and GET /v1/solar/analyze."""
    target = OsmBuilding(
        osm_id="target-addr",
        polygon=Polygon([(-6, -5), (6, -5), (6, 5), (-6, 5)]),
        height_m=9.0,
        is_target=True,
    )
    flat_horizon = HorizonProfile(step_deg=15.0, angles_deg=np.zeros(24, dtype=np.float64))
    mock_geo = GeocodedLocation(
        lat=48.8566,
        lon=2.3522,
        display_name="10 Rue de Rivoli, Paris, France",
    )

    client = TestClient(app)

    # Missing both address and lat/lon should fail validation
    bad_req = client.post("/v1/solar/analyze", json={"radius_m": 35.0})
    assert bad_req.status_code == 422

    with (
        patch("app.services.pipeline_runner.geocode_address", new=AsyncMock(return_value=mock_geo)),
        patch("app.services.pipeline_runner.fetch_osm_buildings", new=AsyncMock(return_value=(target, []))),
        patch("app.services.pipeline_runner.fetch_average_cloud_cover", new=AsyncMock(return_value=35.0)),
        patch("app.services.pipeline_runner.fetch_terrain_horizon", new=AsyncMock(return_value=flat_horizon)),
    ):
        post_resp = client.post(
            "/v1/solar/analyze",
            json={"address": "10 Rue de Rivoli, Paris", "radius_m": 35.0},
        )
        assert post_resp.status_code == 200
        post_data = post_resp.json()["data"]
        assert post_data["location"]["lat"] == 48.8566
        assert post_data["location"]["lon"] == 2.3522
        assert post_data["location"]["address"] == "10 Rue de Rivoli, Paris, France"
        assert post_data["placement"]["total_panels"] > 0

        get_resp = client.get(
            "/v1/solar/analyze",
            params={"address": "10 Rue de Rivoli, Paris", "radius_m": 35.0},
        )
        assert get_resp.status_code == 200
        assert get_resp.json()["data"]["placement"]["total_panels"] > 0


def test_quote_endpoint_and_openfreemap_tile_math() -> None:
    """Verify /v1/solar/quote BOM, monthly breakdown, financials, and OFM tile math."""
    from app.providers.openfreemap_provider import lonlat_to_tile, tile_pixel_to_lonlat

    tx_f, ty_f = lonlat_to_tile(2.3502, 48.8511, 14)
    tx, ty = int(tx_f), int(ty_f)
    px = (tx_f - tx) * 4096.0
    py = (ty_f - ty) * 4096.0
    lon_rt, lat_rt = tile_pixel_to_lonlat(tx, ty, px, py, 4096.0, 14)
    assert abs(lon_rt - 2.3502) < 1e-4
    assert abs(lat_rt - 48.8511) < 1e-4

    target = OsmBuilding(
        osm_id="target-quote",
        polygon=Polygon([(-6, -5), (6, -5), (6, 5), (-6, 5)]),
        height_m=9.0,
        is_target=True,
    )
    flat_horizon = HorizonProfile(step_deg=15.0, angles_deg=np.zeros(24, dtype=np.float64))
    client = TestClient(app)

    with (
        patch("app.services.pipeline_runner.fetch_osm_buildings", new=AsyncMock(return_value=(target, []))),
        patch("app.services.pipeline_runner.fetch_average_cloud_cover", new=AsyncMock(return_value=30.0)),
        patch("app.services.pipeline_runner.fetch_terrain_horizon", new=AsyncMock(return_value=flat_horizon)),
    ):
        resp = client.post(
            "/v1/solar/quote",
            json={
                "lat": 48.8511,
                "lon": 2.3502,
                "radius_m": 40.0,
                "monthly_consumption_kwh": 600.0,
                "electricity_rate": 0.28,
                "feed_in_tariff": 0.10,
                "currency": "EUR",
                "roof_material": "metal",
                "include_battery": True,
                "battery_kwh": 10.0,
                "incentive_amount": 2000.0,
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data["energy_yield"]["monthly_breakdown"]) == 12
        assert data["energy_yield"]["annual_production_kwh"] > 0
        assert data["system_bom"]["recommended_inverter_type"] == "hybrid"
        assert data["system_bom"]["battery_kwh"] == 10.0
        assert data["financials"]["currency"] == "EUR"
        assert data["financials"]["net_capex"] < data["financials"]["gross_capex"]
        assert data["financials"]["payback_years"] > 0


def test_address_autocomplete_endpoint() -> None:
    """Verify /v1/solar/autocomplete returns scoped suggestions."""
    client = TestClient(app)
    mock_matches = [
        GeocodedLocation(
            lat=48.8511,
            lon=2.3502,
            display_name="1 Rue Maître Albert, Paris, France",
            city="Paris",
            country="France",
            country_code="FR",
        )
    ]
    with patch("app.api.routes.autocomplete_address", new=AsyncMock(return_value=mock_matches)):
        resp = client.get(
            "/v1/solar/autocomplete",
            params={"q": "1 Rue Maitre", "country_code": "FR", "city": "Paris"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["display_name"] == "1 Rue Maître Albert, Paris, France"
        assert body["data"][0]["city"] == "Paris"
        assert body["data"][0]["country"] == "France"
        assert body["data"][0]["country_code"] == "FR"


def test_address_autocomplete_global_endpoint() -> None:
    """Verify /v1/solar/autocomplete works globally without country/state/city filters."""
    client = TestClient(app)
    mock_matches = [
        GeocodedLocation(
            lat=31.6574,
            lon=74.8596,
            display_name="Sector 4, D - Block, Ranjit Avenue, Amritsar, Punjab, India",
            city="Amritsar",
            state="Punjab",
            country="India",
            country_code="IN",
            postcode="143001",
        )
    ]
    with patch("app.api.routes.autocomplete_address", new=AsyncMock(return_value=mock_matches)):
        resp = client.get(
            "/v1/solar/autocomplete",
            params={"q": "District Shopping Complex, Ranjit Avenue"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["city"] == "Amritsar"
        assert body["data"][0]["country"] == "India"
        assert body["data"][0]["country_code"] == "IN"


def test_custom_footprint_solar_quote() -> None:
    """Verify /v1/solar/quote accepts a user-edited custom_footprint and recalculates panels and roof facets."""
    client = TestClient(app)
    # Define a 15m x 10m rectangular custom building footprint around (-35.20945, 149.07613)
    frame = LocalMetricFrame.from_lat_lon(-35.20945, 149.07613)
    custom_local = [(-7.5, -5.0), (7.5, -5.0), (7.5, 5.0), (-7.5, 5.0)]
    custom_wgs84 = [list(frame.local_to_lonlat(x, y)) for x, y in custom_local]
    custom_wgs84.append(custom_wgs84[0])

    resp = client.post(
        "/v1/solar/quote",
        json={
            "lat": -35.20945,
            "lon": 149.07613,
            "custom_footprint": custom_wgs84,
        },
    )
    assert resp.status_code == 200
    data = resp.json().get("data", {})
    assert data is not None

    # Check that the target building geometry matches the custom footprint
    bldg_features = data["geojson"]["buildings"]["features"]
    target_bldg = [f for f in bldg_features if f["properties"].get("role") == "target"]
    assert len(target_bldg) == 1
    assert target_bldg[0]["properties"].get("custom_edited") is True

    # Check that roof facets and panels are generated
    assert len(data["roof_facets"]) >= 1
    assert data["roof_facets"][0]["area_m2"] == pytest.approx(150.0, rel=0.05)
    assert data["system_bom"]["panel_count"] > 0
    assert len(data["geojson"]["panels"]["features"]) == data["system_bom"]["panel_count"]
