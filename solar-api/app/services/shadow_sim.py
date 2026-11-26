"""Vectorized 3D rooftop shadow simulation against buildings, trees, and terrain horizon."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from app.core.solar_math import sample_annual_sun_positions
from app.providers.dsm_provider import LocalElevationGrid
from app.providers.osm_provider import OsmBuilding
from app.providers.weather_provider import HorizonProfile
from app.services.height_analysis import polygon_grid_mask

DEG_TO_RAD = math.pi / 180.0


@dataclass(frozen=True, slots=True)
class ShadowSimulationResult:
    """Annual solar access (0..1) grid over the target building."""

    solar_access_grid: NDArray[np.float32]
    resolution_m: float
    min_east_m: float
    max_north_m: float

    def mean_access_for_polygon(self, poly: BaseGeometry) -> float:
        """Compute mean solar access (0..1) for grid cells inside a polygon."""
        rows, cols = self.solar_access_grid.shape
        east_centers = self.min_east_m + (np.arange(cols) + 0.5) * self.resolution_m
        north_centers = self.max_north_m - (np.arange(rows) + 0.5) * self.resolution_m
        ee, nn = np.meshgrid(east_centers, north_centers)
        minx, miny, maxx, maxy = poly.bounds
        bbox = (ee >= minx) & (ee <= maxx) & (nn >= miny) & (nn <= maxy)
        if not np.any(bbox):
            return 1.0

        from shapely import contains_xy

        ys, xs = np.where(bbox)
        inside = contains_xy(poly, ee[ys, xs], nn[ys, xs])
        if not np.any(inside):
            return 1.0
        vals = self.solar_access_grid[ys[inside], xs[inside]]
        valid = vals[~np.isnan(vals)]
        if len(valid) == 0:
            return 1.0
        return float(np.mean(valid))


def _build_osm_obstacle_grid(
    target: OsmBuilding,
    neighbors: list[OsmBuilding],
    radius_m: float,
    resolution_m: float,
) -> LocalElevationGrid:
    """Create a synthetic nDSM grid from OSM building polygons when no DSM is present."""
    size_px = int(round((2.0 * radius_m) / resolution_m))
    ndsm = np.zeros((size_px, size_px), dtype=np.float32)
    dummy = LocalElevationGrid(
        dsm=ndsm,
        dtm=ndsm,
        ndsm=ndsm,
        resolution_m=resolution_m,
        min_east_m=-radius_m,
        max_north_m=radius_m,
    )
    t_mask = polygon_grid_mask(target.polygon, dummy)
    ndsm[t_mask] = target.height_m

    for b in neighbors:
        b_mask = polygon_grid_mask(b.polygon, dummy)
        ndsm[b_mask] = np.maximum(ndsm[b_mask], b.height_m)

    return LocalElevationGrid(
        dsm=ndsm,
        dtm=np.zeros_like(ndsm),
        ndsm=ndsm,
        resolution_m=resolution_m,
        min_east_m=-radius_m,
        max_north_m=radius_m,
    )


def simulate_annual_shadows(
    lat: float,
    lon: float,
    target: OsmBuilding,
    neighbors: list[OsmBuilding],
    grid: LocalElevationGrid | None,
    horizon: HorizonProfile | None,
    radius_m: float,
    resolution_m: float,
    max_ray_m: float = 55.0,
) -> ShadowSimulationResult:
    """Compute annual GHI-weighted solar access (0..1) for every target roof pixel."""
    obs_grid = (
        grid
        if grid is not None
        else _build_osm_obstacle_grid(target, neighbors, radius_m, resolution_m)
    )
    rows, cols = obs_grid.ndsm.shape
    solar_access = np.full((rows, cols), np.nan, dtype=np.float32)

    target_mask = polygon_grid_mask(target.polygon, obs_grid)
    ys, xs = np.where(target_mask)
    if len(ys) == 0:
        return ShadowSimulationResult(
            solar_access_grid=solar_access,
            resolution_m=obs_grid.resolution_m,
            min_east_m=obs_grid.min_east_m,
            max_north_m=obs_grid.max_north_m,
        )

    alt_deg, az_deg, weights = sample_annual_sun_positions(lat, lon, step_days=15, step_hours=1.0)
    if len(alt_deg) == 0:
        solar_access[ys, xs] = 0.0
        return ShadowSimulationResult(
            solar_access_grid=solar_access,
            resolution_m=obs_grid.resolution_m,
            min_east_m=obs_grid.min_east_m,
            max_north_m=obs_grid.max_north_m,
        )

    z0 = obs_grid.ndsm[ys, xs].astype(np.float64)
    # Start ray marching 2 pixels away to avoid self-intersection on sloped roofs
    step_m = max(1.0, obs_grid.resolution_m)
    distances = np.arange(step_m * 2.0, max_ray_m + step_m, step_m)
    accumulated = np.zeros(len(ys), dtype=np.float64)

    for alt, az, w in zip(alt_deg, az_deg, weights, strict=True):
        if horizon is not None and alt <= horizon.altitude_at(float(az)):
            continue

        az_rad = float(az) * DEG_TO_RAD
        tan_alt = math.tan(float(alt) * DEG_TO_RAD)
        dx_px = (math.sin(az_rad) * distances) / obs_grid.resolution_m
        dy_px = -(math.cos(az_rad) * distances) / obs_grid.resolution_m
        dz = tan_alt * distances

        # Shape: (n_pixels, n_steps)
        ray_x = np.rint(xs[:, None] + dx_px[None, :]).astype(np.int32)
        ray_y = np.rint(ys[:, None] + dy_px[None, :]).astype(np.int32)
        in_bounds = (ray_x >= 0) & (ray_x < cols) & (ray_y >= 0) & (ray_y < rows)

        safe_x = np.clip(ray_x, 0, cols - 1)
        safe_y = np.clip(ray_y, 0, rows - 1)
        obs_h = obs_grid.ndsm[safe_y, safe_x]
        ray_z = z0[:, None] + dz[None, :]

        # Add tiny 0.25m tolerance so adjacent roof pixels don't false-shadow
        blocked = np.any(in_bounds & (obs_h > (ray_z + 0.25)), axis=1)
        accumulated += np.where(~blocked, float(w), 0.0)

    solar_access[ys, xs] = np.clip(accumulated, 0.0, 1.0).astype(np.float32)
    return ShadowSimulationResult(
        solar_access_grid=solar_access,
        resolution_m=obs_grid.resolution_m,
        min_east_m=obs_grid.min_east_m,
        max_north_m=obs_grid.max_north_m,
    )
