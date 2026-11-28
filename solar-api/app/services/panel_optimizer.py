"""Optimized 2D solar panel placement and annual kWh yield estimation."""

from __future__ import annotations

from dataclasses import dataclass

from shapely import affinity
from shapely.geometry import Polygon, box

from app.core.solar_math import estimate_annual_poa_kwh_per_kwp
from app.services.roof_planes import RoofFacet
from app.services.shadow_sim import ShadowSimulationResult
from app.services.usable_area import UsableFacet


@dataclass(frozen=True, slots=True)
class PlacedPanel:
    """Single placed solar panel in local meters."""

    panel_id: str
    facet_id: str
    polygon: Polygon
    orientation: str
    watts: int
    solar_access: float
    estimated_annual_kwh: float


@dataclass(frozen=True, slots=True)
class FacetPlacementResult:
    """Optimal panel layout for one roof facet."""

    facet: RoofFacet
    usable_area_m2: float
    mean_solar_access: float
    panels: list[PlacedPanel]
    estimated_annual_kwh: float


def _pack_polygon(
    poly: Polygon,
    angle_deg: float,
    pw: float,
    ph: float,
    gap_m: float = 0.05,
) -> list[Polygon]:
    """Pack axis-aligned rectangles of size (pw, ph) inside poly rotated by angle_deg."""
    origin = poly.centroid
    rot_poly = affinity.rotate(poly, -angle_deg, origin=origin)
    minx, miny, maxx, maxy = rot_poly.bounds

    step_x = pw + gap_m
    step_y = ph + gap_m
    packed: list[Polygon] = []

    y = miny
    while y + ph <= maxy + 1e-6:
        x = minx
        while x + pw <= maxx + 1e-6:
            candidate = box(x, y, x + pw, y + ph)
            if rot_poly.contains(candidate):
                placed = affinity.rotate(candidate, angle_deg, origin=origin)
                packed.append(placed)
            x += step_x
        y += step_y

    return packed


def optimize_panel_placement(
    lat: float,
    lon: float,
    usable_facets: list[UsableFacet],
    shadows: ShadowSimulationResult,
    avg_cloud_cover_pct: float,
    panel_width_m: float,
    panel_height_m: float,
    panel_watts: int,
    system_losses: float,
) -> list[FacetPlacementResult]:
    """Try portrait and landscape orientations per usable facet and pick max annual kWh."""
    results: list[FacetPlacementResult] = []
    panel_counter = 1

    for uf in usable_facets:
        facet = uf.facet
        if not uf.usable_polygons:
            results.append(
                FacetPlacementResult(
                    facet=facet,
                    usable_area_m2=uf.usable_area_m2,
                    mean_solar_access=uf.mean_solar_access,
                    panels=[],
                    estimated_annual_kwh=0.0,
                )
            )
            continue

        # Align panel grid with the roof ridge/eaves (rotate azimuth normal to +Y axis)
        grid_angle = (-facet.azimuth_deg) % 360.0
        specific_yield = estimate_annual_poa_kwh_per_kwp(
            lat=lat,
            lon=lon,
            tilt_deg=facet.tilt_deg,
            azimuth_deg=facet.azimuth_deg,
            avg_cloud_cover_pct=avg_cloud_cover_pct,
            system_losses=system_losses,
        )
        kwp_per_panel = panel_watts / 1000.0

        best_polys: list[Polygon] = []
        best_orientation = "portrait"

        for orient, (w, h) in (
            ("portrait", (panel_width_m, panel_height_m)),
            ("landscape", (panel_height_m, panel_width_m)),
        ):
            all_packed: list[Polygon] = []
            for poly in uf.usable_polygons:
                all_packed.extend(_pack_polygon(poly, grid_angle, w, h))
            if len(all_packed) > len(best_polys):
                best_polys = all_packed
                best_orientation = orient

        placed_panels: list[PlacedPanel] = []
        facet_kwh = 0.0
        for ppoly in best_polys:
            sa = shadows.mean_access_for_polygon(ppoly)
            p_kwh = round(kwp_per_panel * specific_yield * sa, 1)
            facet_kwh += p_kwh
            placed_panels.append(
                PlacedPanel(
                    panel_id=f"panel-{panel_counter}",
                    facet_id=facet.facet_id,
                    polygon=ppoly,
                    orientation=best_orientation,
                    watts=panel_watts,
                    solar_access=round(sa, 3),
                    estimated_annual_kwh=p_kwh,
                )
            )
            panel_counter += 1

        results.append(
            FacetPlacementResult(
                facet=facet,
                usable_area_m2=uf.usable_area_m2,
                mean_solar_access=uf.mean_solar_access,
                panels=placed_panels,
                estimated_annual_kwh=round(facet_kwh, 1),
            )
        )

    return results
