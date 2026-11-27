"""Solar analysis, GeoTIFF upload, and 3D mesh endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile, status

from app.providers.dsm_provider import (
    InvalidRasterError,
    save_uploaded_raster,
)
from app.providers.geocoding_provider import (
    GeocodingError,
    autocomplete_address,
)
from app.schemas.solar import (
    AddressSuggestion,
    AnalyzeRequest,
    AnalyzeResponseData,
    ApiResponse,
    QuoteRequest,
    QuoteResponseData,
    UploadDsmResponseData,
)
from app.services.pipeline_runner import (
    assemble_analysis_outputs,
    execute_pipeline,
)
from app.services.quote_engine import build_quote
from app.services.roof_planes import RoofFacet, build_3d_scene_glb

# Backwards compatibility aliases
_execute_pipeline = execute_pipeline
_assemble_analysis_outputs = assemble_analysis_outputs

router = APIRouter()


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
            city=m.city,
            country=m.country,
            country_code=m.country_code,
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
        ) = await execute_pipeline(req)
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

    location_info, facet_summaries, placement_summary, geojson = assemble_analysis_outputs(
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
        ) = await execute_pipeline(req)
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

    location_info, facet_summaries, placement_summary, geojson = assemble_analysis_outputs(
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
        ) = await execute_pipeline(req)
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
