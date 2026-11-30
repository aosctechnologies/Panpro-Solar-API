"""Orchestration pipeline for solar site analysis, geometric processing, and output assembly."""

from __future__ import annotations

import asyncio
from typing import Any

from shapely import affinity
from shapely.geometry import Polygon as ShapelyPolygon, mapping
from shapely.ops import unary_union

from app.providers.dsm_provider import (
    LocalElevationGrid,
    load_elevation_grid,
)
from app.providers.geo_utils import LocalMetricFrame
from app.providers.geocoding_provider import (
    geocode_address,
    reverse_geocode,
)
from app.providers.osm_provider import OsmBuilding, fetch_osm_buildings
from app.providers.weather_provider import fetch_average_cloud_cover, fetch_terrain_horizon
from app.schemas.solar import (
    AnalyzeRequest,
    GeoJSONFeature,
    GeoJSONFeatureCollection,
    PlacementSummary,
    RoofFacetSummary,
)
from app.services.dsm_void_detector import carve_building_voids
from app.services.height_analysis import HeightAnalysisResult, analyze_heights
from app.services.panel_optimizer import FacetPlacementResult, optimize_panel_placement
from app.services.roof_planes import RoofFacet, detect_roof_facets
from app.services.shadow_sim import simulate_annual_shadows
from app.services.usable_area import UsableFacet, compute_usable_facets


async def execute_pipeline(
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
        if req.address and req.address.strip():
            resolved_address = req.address.strip()
            resolved_building_name = resolved_address.split(",")[0].strip() or None
            rev_task = None
        else:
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
    osm_task = fetch_osm_buildings(
        lat, lon, req.radius_m, frame, target_building_id=req.target_building_id
    )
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

    # Apply manual parallax/relief displacement nudge in meters if specified
    if req.nudge_east_m != 0.0 or req.nudge_north_m != 0.0:
        target = OsmBuilding(
            osm_id=target.osm_id,
            polygon=affinity.translate(target.polygon, xoff=req.nudge_east_m, yoff=req.nudge_north_m),
            height_m=target.height_m,
            is_target=target.is_target,
            name=target.name,
        )

    # Prefer meaningful building/parcel name over generic type labels
    if target.name and target.name.strip().lower() not in {"residential", "house", "building", "yes", "commercial"}:
        resolved_building_name = target.name

    # If the user supplied an edited or custom roof footprint, override the target building geometry
    if req.custom_footprint and len(req.custom_footprint) >= 3:
        try:
            custom_local = [frame.lonlat_to_local(float(pt[0]), float(pt[1])) for pt in req.custom_footprint]
            if custom_local[0] != custom_local[-1]:
                custom_local.append(custom_local[0])
            from shapely.validation import make_valid
            custom_poly = ShapelyPolygon(custom_local)
            if not custom_poly.is_valid:
                custom_poly = make_valid(custom_poly)
                if hasattr(custom_poly, "geoms"):
                    subs = [p for p in custom_poly.geoms if isinstance(p, ShapelyPolygon) and not p.is_empty]
                    custom_poly = max(subs, key=lambda p: p.area) if subs else None
            if isinstance(custom_poly, ShapelyPolygon) and not custom_poly.is_empty and custom_poly.area >= 4.0:
                target = OsmBuilding(
                    osm_id="custom-target",
                    polygon=custom_poly,
                    height_m=target.height_m if target else 7.5,
                    is_target=True,
                    name=resolved_building_name,
                )
        except Exception:
            pass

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
        target, _voids = carve_building_voids(target, grid)

    # Carve any custom user-defined keep-out / exclusion polygons
    if req.exclusion_polygons:
        user_ex_polys = []
        for poly_coords in req.exclusion_polygons:
            if len(poly_coords) >= 3:
                local_coords = [frame.lonlat_to_local(pt[0], pt[1]) for pt in poly_coords]
                if local_coords[0] != local_coords[-1]:
                    local_coords.append(local_coords[0])
                try:
                    p = ShapelyPolygon(local_coords)
                    if p.is_valid and p.area > 0.5:
                        user_ex_polys.append(p)
                except Exception:
                    continue
        if user_ex_polys:
            carved_geom = target.polygon.difference(unary_union(user_ex_polys))
            if isinstance(carved_geom, ShapelyPolygon) and not carved_geom.is_empty and carved_geom.area >= 4.0:
                target = OsmBuilding(
                    osm_id=target.osm_id,
                    polygon=carved_geom,
                    height_m=target.height_m,
                    is_target=target.is_target,
                    name=target.name,
                )

    height_res = analyze_heights(target, neighbors, grid)
    facets = detect_roof_facets(target, grid, lat=lat)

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


def assemble_analysis_outputs(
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
        "osm_id": target.osm_id,
        "building_id": target.osm_id,
        "height_m": height_res.summary.target_building_height_m,
    }
    if target.osm_id == "custom-target":
        target_props["custom_edited"] = True
    if resolved_building_name or target.name:
        target_props["name"] = resolved_building_name or target.name

    building_features: list[GeoJSONFeature] = [
        GeoJSONFeature(
            geometry=mapping(frame.geom_to_wgs84(target.polygon)),
            properties=target_props,
        )
    ]
    for b in neighbors:
        neighbor_props: dict[str, Any] = {
            "role": "neighbor",
            "osm_id": b.osm_id,
            "building_id": b.osm_id,
            "height_m": b.height_m,
        }
        if b.name:
            neighbor_props["name"] = b.name
        building_features.append(
            GeoJSONFeature(
                geometry=mapping(frame.geom_to_wgs84(b.polygon)),
                properties=neighbor_props,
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
                    properties={
                        "facet_id": f.facet_id,
                        "height_m": height_res.summary.target_building_height_m,
                    },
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
                        "height_m": height_res.summary.target_building_height_m,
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
