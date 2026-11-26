"""Solar analysis, GeoTIFF upload, and 3D mesh endpoints."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile, status
from shapely.geometry import mapping

from app.providers.dsm_provider import (
    InvalidRasterError,
    LocalElevationGrid,
    load_elevation_grid,
    save_uploaded_raster,
)
from app.providers.geo_utils import LocalMetricFrame
from app.providers.geocoding_provider import (
    GeocodingError,
    autocomplete_address,
    geocode_address,
    reverse_geocode,
)
from app.providers.osm_provider import OsmBuilding, fetch_osm_buildings
from app.providers.weather_provider import fetch_average_cloud_cover, fetch_terrain_horizon
from app.schemas.solar import (
    AddressSuggestion,
    AnalyzeRequest,
    AnalyzeResponseData,
    ApiResponse,
    GeoJSONFeature,
    GeoJSONFeatureCollection,
    PlacementSummary,
    QuoteRequest,
    QuoteResponseData,
    RoofFacetSummary,
    UploadDsmResponseData,
)
from app.services.height_analysis import HeightAnalysisResult, analyze_heights
from app.services.panel_optimizer import FacetPlacementResult, optimize_panel_placement
from app.services.quote_engine import build_quote
from app.services.roof_planes import RoofFacet, build_3d_scene_glb, detect_roof_facets
from app.services.usable_area import UsableFacet, compute_usable_facets

router = APIRouter()


async def _execute_pipeline(
    req: AnalyzeRequest,
) -> tuple[
    float,
    float,
    str | None,
    str | None,
    float,
    LocalMetricFrame,
    OsmBuilding,
    list[OsmBuilding],
    LocalElevationGrid | None,
    HeightAnalysisResult,
    list[RoofFacet],
    list[UsableFacet],
    list[FacetPlacementResult],
]:
    """Run geocoding, geospatial ingestion, 3D roof detection, shading, and panel optimization."""
    resolved_address: str | None = None
    resolved_building_name: str | None = None
    if req.lat is not None and req.lon is not None:
        lat, lon = req.lat, req.lon
        rev_task = reverse_geocode(lat, lon)
    else:
        assert req.address is not None
        geo = await geocode_address(req.address)
        lat, lon, resolved_address, resolved_building_name = (
            geo.lat,
            geo.lon,
            geo.display_name,
            geo.building_name,
        )
        rev_task = None

    frame = LocalMetricFrame.from_lat_lon(lat, lon)

    # Fetch OSM footprints, Open-Meteo cloud cover, terrain horizon, and reverse geocode concurrently
    osm_task = fetch_osm_buildings(lat, lon, req.radius_m, frame)
    cloud_task = fetch_average_cloud_cover(lat, lon)
    horizon_task = fetch_terrain_horizon(lat, lon)

    if rev_task is not None:
        (target, neighbors), avg_cloud, horizon, rev_geo = await asyncio.gather(
            osm_task,
            cloud_task,
            horizon_task,
            rev_task,
        )
        resolved_address = rev_geo.display_name
        resolved_building_name = rev_geo.building_name
    else:
        (target, neighbors), avg_cloud, horizon = await asyncio.gather(
            osm_task,
            cloud_task,
            horizon_task,
        )

    # If building has an OSM name tag, prefer or fallback to it
    if target.name:
        resolved_building_name = target.name

    grid: LocalElevationGrid | None = None
    if req.dsm_id is not None:
        grid = load_elevation_grid(
            dsm_id=req.dsm_id,
            dtm_id=req.dtm_id,
            frame=frame,
            radius_m=req.radius_m,
            resolution_m=req.grid_resolution_m,
        )

    if grid is not None:
        from app.services.dsm_void_detector import carve_building_voids

        target, _voids = carve_building_voids(target, grid)

    height_res = analyze_heights(target, neighbors, grid)
    facets = detect_roof_facets(target, grid)

    from app.services.shadow_sim import simulate_annual_shadows

    shadows = simulate_annual_shadows(
        lat=lat,
        lon=lon,
        target=target,
        neighbors=neighbors,
        grid=grid,
        horizon=horizon,
        radius_m=req.radius_m,
        resolution_m=req.grid_resolution_m,
    )

    usable_facets = compute_usable_facets(
        facets=facets,
        shadows=shadows,
        grid=grid,
        setback_m=req.setback_m,
        min_solar_access=req.min_solar_access,
    )

    placements = optimize_panel_placement(
        lat=lat,
        lon=lon,
        usable_facets=usable_facets,
        shadows=shadows,
        avg_cloud_cover_pct=avg_cloud,
        panel_width_m=req.panel_width_m,
        panel_height_m=req.panel_height_m,
        panel_watts=req.panel_watts,
        system_losses=req.system_losses,
    )

    return (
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
    )


def _assemble_analysis_outputs(
    req: AnalyzeRequest,
    lat: float,
    lon: float,
    resolved_address: str | None,
    resolved_building_name: str | None,
    frame: LocalMetricFrame,
    target: OsmBuilding,
    neighbors: list[OsmBuilding],
    height_res: HeightAnalysisResult,
    usable_facets: list[UsableFacet],
    placements: list[FacetPlacementResult],
) -> tuple[
    dict[str, Any],
    list[RoofFacetSummary],
    PlacementSummary,
    dict[str, GeoJSONFeatureCollection],
]:
    """Assemble summaries and WGS84 GeoJSON FeatureCollections."""
    target_props: dict[str, Any] = {
        "role": "target",
        "height_m": height_res.summary.target_building_height_m,
    }
    if resolved_building_name or target.name:
        target_props["name"] = resolved_building_name or target.name

    building_features: list[GeoJSONFeature] = [
        GeoJSONFeature(
            geometry=mapping(frame.geom_to_wgs84(target.polygon)),
            properties=target_props,
        )
    ]
    for b in neighbors:
        building_features.append(
            GeoJSONFeature(
                geometry=mapping(frame.geom_to_wgs84(b.polygon)),
                properties={"role": "neighbor", "osm_id": b.osm_id, "height_m": b.height_m},
            )
        )

    tree_features = [
        GeoJSONFeature(
            geometry=mapping(frame.geom_to_wgs84(tpoly)),
            properties={"kind": "tree", "height_m": round(th, 2)},
        )
        for tpoly, th in height_res.tree_polygons
    ]

    facet_features: list[GeoJSONFeature] = []
    usable_features: list[GeoJSONFeature] = []
    panel_features: list[GeoJSONFeature] = []
    facet_summaries: list[RoofFacetSummary] = []

    total_panels = 0
    total_kwh = 0.0
    total_usable_m2 = 0.0
    total_roof_m2 = 0.0
    weighted_sa = 0.0

    for uf, pl in zip(usable_facets, placements, strict=True):
        f = uf.facet
        f_area = round(f.area_m2, 2)
        total_roof_m2 += f_area
        total_usable_m2 += uf.usable_area_m2
        weighted_sa += uf.mean_solar_access * max(f_area, 1.0)

        facet_features.append(
            GeoJSONFeature(
                geometry=mapping(frame.geom_to_wgs84(f.polygon)),
                properties={
                    "facet_id": f.facet_id,
                    "tilt_deg": f.tilt_deg,
                    "azimuth_deg": f.azimuth_deg,
                    "area_m2": f_area,
                    "mean_solar_access": uf.mean_solar_access,
                },
            )
        )

        for upoly in uf.usable_polygons:
            usable_features.append(
                GeoJSONFeature(
                    geometry=mapping(frame.geom_to_wgs84(upoly)),
                    properties={"facet_id": f.facet_id},
                )
            )

        for panel in pl.panels:
            panel_features.append(
                GeoJSONFeature(
                    geometry=mapping(frame.geom_to_wgs84(panel.polygon)),
                    properties={
                        "panel_id": panel.panel_id,
                        "facet_id": panel.facet_id,
                        "orientation": panel.orientation,
                        "watts": panel.watts,
                        "solar_access": panel.solar_access,
                        "estimated_annual_kwh": panel.estimated_annual_kwh,
                    },
                )
            )

        total_panels += len(pl.panels)
        total_kwh += pl.estimated_annual_kwh

        facet_summaries.append(
            RoofFacetSummary(
                facet_id=f.facet_id,
                area_m2=f_area,
                usable_area_m2=uf.usable_area_m2,
                tilt_deg=f.tilt_deg,
                azimuth_deg=f.azimuth_deg,
                mean_solar_access=uf.mean_solar_access,
                panel_count=len(pl.panels),
                estimated_annual_kwh=pl.estimated_annual_kwh,
            )
        )

    mean_sa_all = round(weighted_sa / max(total_roof_m2, 1.0), 3)
    placement_summary = PlacementSummary(
        total_panels=total_panels,
        total_capacity_kwp=round((total_panels * req.panel_watts) / 1000.0, 2),
        total_usable_area_m2=round(total_usable_m2, 2),
        total_roof_area_m2=round(total_roof_m2, 2),
        estimated_annual_kwh=round(total_kwh, 1),
        mean_solar_access=mean_sa_all,
    )

    location_info: dict[str, Any] = {"lat": lat, "lon": lon}
    if resolved_address is not None:
        location_info["address"] = resolved_address
    if resolved_building_name is not None:
        location_info["building_name"] = resolved_building_name

    geojson = {
        "buildings": GeoJSONFeatureCollection(features=building_features),
        "trees": GeoJSONFeatureCollection(features=tree_features),
        "roof_facets": GeoJSONFeatureCollection(features=facet_features),
        "usable_area": GeoJSONFeatureCollection(features=usable_features),
        "panels": GeoJSONFeatureCollection(features=panel_features),
    }
    return location_info, facet_summaries, placement_summary, geojson


@router.get("/health", response_model=ApiResponse[dict[str, str]])
async def health_check() -> ApiResponse[dict[str, str]]:
    """Service readiness probe."""
    return ApiResponse(success=True, data={"status": "ok"})


@router.get("/v1/solar/autocomplete", response_model=ApiResponse[list[AddressSuggestion]])
async def address_autocomplete(
    q: Annotated[str, Query(min_length=2, description="Partial address query")],
    country_code: Annotated[str | None, Query(max_length=2)] = None,
    state: Annotated[str | None, Query()] = None,
    city: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
) -> ApiResponse[list[AddressSuggestion]]:
    """Return address autocomplete suggestions biased by Country/State/City."""
    matches = await autocomplete_address(
        query=q,
        country_code=country_code,
        state=state,
        city=city,
        limit=limit,
    )
    suggestions = [
        AddressSuggestion(
            display_name=m.display_name,
            lat=m.lat,
            lon=m.lon,
            postcode=m.postcode,
            state=m.state,
        )
        for m in matches
    ]
    return ApiResponse(success=True, data=suggestions)


@router.post(
    "/v1/solar/upload-dsm",
    response_model=ApiResponse[UploadDsmResponseData],
    status_code=status.HTTP_201_CREATED,
)
async def upload_dsm(file: Annotated[UploadFile, File(...)]) -> ApiResponse[UploadDsmResponseData]:
    """Upload a GeoTIFF DSM or DTM raster for high-precision 3D roof & tree analysis."""
    content = await file.read()
    try:
        meta = save_uploaded_raster(content, file.filename or "upload.tif")
    except InvalidRasterError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RASTER", "message": str(exc)},
        ) from exc

    data = UploadDsmResponseData(**meta)  # type: ignore[arg-type]
    return ApiResponse(success=True, data=data)


@router.get("/v1/solar/analyze", response_model=ApiResponse[AnalyzeResponseData])
async def analyze_solar_query(
    address: Annotated[str | None, Query(description="Home or site address")] = None,
    lat: Annotated[float | None, Query(ge=-90.0, le=90.0)] = None,
    lon: Annotated[float | None, Query(ge=-180.0, le=180.0)] = None,
    dsm_id: Annotated[str | None, Query()] = None,
    dtm_id: Annotated[str | None, Query()] = None,
    radius_m: Annotated[float, Query(ge=20.0, le=200.0)] = 60.0,
) -> ApiResponse[AnalyzeResponseData]:
    """Quick GET endpoint to analyze a site by home address or lat/lon query parameters."""
    try:
        req = AnalyzeRequest(
            address=address,
            lat=lat,
            lon=lon,
            dsm_id=dsm_id,
            dtm_id=dtm_id,
            radius_m=radius_m,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_LOCATION", "message": str(exc)},
        ) from exc
    return await analyze_solar(req)


@router.post("/v1/solar/analyze", response_model=ApiResponse[AnalyzeResponseData])
async def analyze_solar(req: AnalyzeRequest) -> ApiResponse[AnalyzeResponseData]:
    """Run full rooftop solar analysis, shadow simulation, and optimal panel placement."""
    try:
        (
            lat,
            lon,
            resolved_address,
            resolved_building_name,
            _avg_cloud,
            frame,
            target,
            neighbors,
            grid,
            height_res,
            _facets,
            usable_facets,
            placements,
        ) = await _execute_pipeline(req)
    except GeocodingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "GEOCODING_FAILED", "message": str(exc)},
        ) from exc
    except InvalidRasterError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RASTER", "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "UPSTREAM_OR_PIPELINE_ERROR",
                "message": str(exc) or type(exc).__name__,
            },
        ) from exc

    location_info, facet_summaries, placement_summary, geojson = _assemble_analysis_outputs(
        req=req,
        lat=lat,
        lon=lon,
        resolved_address=resolved_address,
        resolved_building_name=resolved_building_name,
        frame=frame,
        target=target,
        neighbors=neighbors,
        height_res=height_res,
        usable_facets=usable_facets,
        placements=placements,
    )

    data = AnalyzeResponseData(
        data_mode="dsm" if grid is not None else "osm_fallback",
        location=location_info,
        building_heights=height_res.summary,
        roof_facets=facet_summaries,
        surrounding_objects=height_res.surrounding_objects,
        placement=placement_summary,
        geojson=geojson,
    )

    return ApiResponse(
        success=True,
        data=data,
        meta={"data_quality": "high_precision_dsm" if grid is not None else "osm_fallback"},
    )


@router.post("/v1/solar/quote", response_model=ApiResponse[QuoteResponseData])
async def generate_solar_quote(req: QuoteRequest) -> ApiResponse[QuoteResponseData]:
    """Full engineering estimation, BOM, monthly yield, and 25-year financial quotation."""
    try:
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
            _facets,
            usable_facets,
            placements,
        ) = await _execute_pipeline(req)
    except GeocodingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "GEOCODING_FAILED", "message": str(exc)},
        ) from exc
    except InvalidRasterError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RASTER", "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "UPSTREAM_OR_PIPELINE_ERROR",
                "message": str(exc) or type(exc).__name__,
            },
        ) from exc

    location_info, facet_summaries, placement_summary, geojson = _assemble_analysis_outputs(
        req=req,
        lat=lat,
        lon=lon,
        resolved_address=resolved_address,
        resolved_building_name=resolved_building_name,
        frame=frame,
        target=target,
        neighbors=neighbors,
        height_res=height_res,
        usable_facets=usable_facets,
        placements=placements,
    )

    energy_yield, system_bom, financials, assumptions = build_quote(
        req=req,
        lat=lat,
        lon=lon,
        avg_cloud_cover_pct=avg_cloud,
        building_heights=height_res.summary,
        roof_facets=facet_summaries,
        placement=placement_summary,
    )

    data = QuoteResponseData(
        data_mode="dsm" if grid is not None else "osm_fallback",
        location=location_info,
        building_heights=height_res.summary,
        roof_facets=facet_summaries,
        placement=placement_summary,
        energy_yield=energy_yield,
        system_bom=system_bom,
        financials=financials,
        assumptions_used=assumptions,
        geojson=geojson,
    )

    return ApiResponse(
        success=True,
        data=data,
        meta={"data_quality": "high_precision_dsm" if grid is not None else "osm_fallback"},
    )


@router.post("/v1/solar/mesh.glb")
async def export_3d_mesh(req: AnalyzeRequest) -> Response:
    """Export 3D reconstructed building, neighbors, trees, and panels as binary glTF (.glb)."""
    try:
        (
            _lat,
            _lon,
            _resolved_address,
            _resolved_building_name,
            _avg_cloud,
            _frame,
            target,
            neighbors,
            _grid,
            height_res,
            facets,
            _usable_facets,
            placements,
        ) = await _execute_pipeline(req)
    except GeocodingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "GEOCODING_FAILED", "message": str(exc)},
        ) from exc
    except InvalidRasterError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RASTER", "message": str(exc)},
        ) from exc

    placed_polys: list[tuple[Any, RoofFacet]] = []
    for pl in placements:
        for panel in pl.panels:
            placed_polys.append((panel.polygon, pl.facet))

    glb_bytes = build_3d_scene_glb(
        target=target,
        facets=facets,
        neighbors=neighbors,
        tree_polygons=height_res.tree_polygons,
        placed_panel_polys=placed_polys,
    )
    return Response(
        content=glb_bytes,
        media_type="model/gltf-binary",
        headers={"Content-Disposition": 'attachment; filename="solar-site.glb"'},
    )
