"""Usable rooftop area calculation (setbacks, obstructions, and shading threshold)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from app.providers.dsm_provider import LocalElevationGrid
from app.services.roof_planes import RoofFacet
from app.services.shadow_sim import ShadowSimulationResult


@dataclass(frozen=True, slots=True)
class UsableFacet:
    """Roof facet paired with its setback- and shade-filtered usable polygon."""

    facet: RoofFacet
    usable_polygons: list[Polygon]
    usable_area_m2: float
    mean_solar_access: float


def _extract_polygons(geom: object) -> list[Polygon]:
    """Flatten Shapely Polygon / MultiPolygon / GeometryCollection into valid Polygons."""
    if isinstance(geom, Polygon):
        return [geom] if not geom.is_empty and geom.area > 0.5 else []
    if isinstance(geom, MultiPolygon):
        return [g for g in geom.geoms if not g.is_empty and g.area > 0.5]
    geoms = getattr(geom, "geoms", None)
    if geoms is not None:
        out: list[Polygon] = []
        for g in geoms:
            out.extend(_extract_polygons(g))
        return out
    return []


def compute_usable_facets(
    facets: list[RoofFacet],
    shadows: ShadowSimulationResult,
    grid: LocalElevationGrid | None,
    setback_m: float,
    min_solar_access: float,
) -> list[UsableFacet]:
    """Apply fire setbacks, shading filter, and DSM obstruction removal per facet."""
    results: list[UsableFacet] = []
    res = shadows.resolution_m
    rows, cols = shadows.solar_access_grid.shape
    east_centers = shadows.min_east_m + (np.arange(cols) + 0.5) * res
    north_centers = shadows.max_north_m - (np.arange(rows) + 0.5) * res

    for facet in facets:
        inset = facet.polygon.buffer(-setback_m) if setback_m > 0.0 else facet.polygon
        if inset.is_empty:
            results.append(
                UsableFacet(
                    facet=facet,
                    usable_polygons=[],
                    usable_area_m2=0.0,
                    mean_solar_access=shadows.mean_access_for_polygon(facet.polygon),
                )
            )
            continue

        # Build exclusion boxes for heavily shaded or obstructed pixels
        blocked_boxes: list[Polygon] = []
        minx, miny, maxx, maxy = inset.bounds
        xs_idx = np.where((east_centers >= minx - res) & (east_centers <= maxx + res))[0]
        ys_idx = np.where((north_centers >= miny - res) & (north_centers <= maxy + res))[0]

        a, b_coef, c = facet.plane_coeffs
        for y in ys_idx:
            ny = float(north_centers[y])
            for x in xs_idx:
                ex = float(east_centers[x])
                sa = shadows.solar_access_grid[y, x]
                is_shaded = not np.isnan(sa) and float(sa) < min_solar_access
                is_obstruction = False
                if grid is not None and y < grid.ndsm.shape[0] and x < grid.ndsm.shape[1]:
                    plane_z = a * ex + b_coef * ny + c
                    if abs(float(grid.ndsm[y, x]) - plane_z) > 0.45:
                        is_obstruction = True
                if is_shaded or is_obstruction:
                    half = res * 0.5
                    blocked_boxes.append(box(ex - half, ny - half, ex + half, ny + half))

        usable_geom = inset
        if blocked_boxes:
            usable_geom = inset.difference(unary_union(blocked_boxes))

        polys = _extract_polygons(usable_geom)
        area_2d = sum(p.area for p in polys)
        import math

        cos_t = max(0.2, math.cos(math.radians(facet.tilt_deg)))
        usable_area_3d = round(area_2d / cos_t, 2)
        mean_sa = shadows.mean_access_for_polygon(usable_geom if polys else facet.polygon)

        results.append(
            UsableFacet(
                facet=facet,
                usable_polygons=polys,
                usable_area_m2=usable_area_3d,
                mean_solar_access=round(mean_sa, 3),
            )
        )

    return results
