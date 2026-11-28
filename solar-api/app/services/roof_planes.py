"""Roof slope/orientation detection (RANSAC) and 3D building mesh (.glb) reconstruction."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import trimesh
from numpy.typing import NDArray
from shapely.geometry import MultiPoint, MultiPolygon, Polygon

from app.providers.dsm_provider import LocalElevationGrid
from app.providers.osm_provider import OsmBuilding
from app.services.height_analysis import polygon_grid_mask

RAD_TO_DEG = 180.0 / math.pi


@dataclass(frozen=True, slots=True)
class RoofFacet:
    """Detected roof plane in local meters."""

    facet_id: str
    polygon: Polygon
    tilt_deg: float
    azimuth_deg: float
    mean_height_m: float
    plane_coeffs: tuple[float, float, float]  # z = a*east + b*north + c

    @property
    def area_m2(self) -> float:
        """True 3D surface area adjusted for roof tilt."""
        cos_t = max(0.2, math.cos(math.radians(self.tilt_deg)))
        return float(self.polygon.area) / cos_t


def _plane_to_tilt_azimuth(a: float, b: float) -> tuple[float, float]:
    """Convert plane z = a*east + b*north + c to (tilt_deg, azimuth_deg clockwise from N)."""
    slope_mag = math.hypot(a, b)
    tilt_deg = math.degrees(math.atan(slope_mag))
    if slope_mag < 1e-3:
        return 0.0, 180.0
    # Downhill normal horizontal direction: (-a, -b) in (east, north)
    az_rad = math.atan2(-a, -b)
    azimuth_deg = (az_rad * RAD_TO_DEG) % 360.0
    return round(tilt_deg, 2), round(azimuth_deg, 2)


def _fit_plane_lstsq(pts: NDArray[np.float64]) -> tuple[float, float, float]:
    """Fit z = a*x + b*y + c via least squares."""
    design = np.column_stack([pts[:, 0], pts[:, 1], np.ones(len(pts))])
    coeffs, _, _, _ = np.linalg.lstsq(design, pts[:, 2], rcond=None)
    return float(coeffs[0]), float(coeffs[1]), float(coeffs[2])


def _dominant_roof_azimuth(polygon: Polygon, lat: float = 0.0) -> float:
    """Estimate dominant sun-facing roof azimuth (deg clockwise from N) from footprint walls."""
    try:
        mrr = polygon.minimum_rotated_rectangle
        coords = list(mrr.exterior.coords)
        if len(coords) < 5:
            return 0.0 if lat < 0 else 180.0

        # Identify longest wall/ridge edge in local (east, north) meters
        best_len = -1.0
        best_dx, best_dy = 1.0, 0.0
        for i in range(4):
            dx = float(coords[i + 1][0] - coords[i][0])
            dy = float(coords[i + 1][1] - coords[i][1])
            seg_len = math.hypot(dx, dy)
            if seg_len > best_len:
                best_len = seg_len
                best_dx, best_dy = dx, dy

        if best_len < 1e-3:
            return 0.0 if lat < 0 else 180.0

        # Two perpendicular roof slope normals: (-dy, dx) and (dy, -dx)
        n1 = (-best_dy, best_dx)
        n2 = (best_dy, -best_dx)
        # Prefer North-facing (dy > 0) in Southern Hemisphere, South-facing (dy < 0) in Northern
        chosen = max((n1, n2), key=lambda n: n[1] if lat < 0 else -n[1])
        az_deg = (math.atan2(chosen[0], chosen[1]) * RAD_TO_DEG) % 360.0
        return round(az_deg, 1)
    except Exception:
        return 0.0 if lat < 0 else 180.0


def detect_roof_facets(
    target: OsmBuilding,
    grid: LocalElevationGrid | None,
    min_facet_area_m2: float = 6.0,
    max_facets: int = 6,
    lat: float = 0.0,
) -> list[RoofFacet]:
    """Segment target building roof into planar facets with tilt & azimuth."""
    default_azimuth = _dominant_roof_azimuth(target.polygon, lat)
    if grid is None:
        return [
            RoofFacet(
                facet_id="facet-1",
                polygon=target.polygon,
                tilt_deg=0.0,
                azimuth_deg=default_azimuth,
                mean_height_m=target.height_m,
                plane_coeffs=(0.0, 0.0, target.height_m),
            )
        ]

    mask = polygon_grid_mask(target.polygon, grid)
    ys, xs = np.where(mask)
    if len(ys) < 9:
        return [
            RoofFacet(
                facet_id="facet-1",
                polygon=target.polygon,
                tilt_deg=0.0,
                azimuth_deg=default_azimuth,
                mean_height_m=target.height_m,
                plane_coeffs=(0.0, 0.0, target.height_m),
            )
        ]

    east = grid.min_east_m + (xs + 0.5) * grid.resolution_m
    north = grid.max_north_m - (ys + 0.5) * grid.resolution_m
    heights = grid.ndsm[ys, xs].astype(np.float64)
    points = np.column_stack([east, north, heights])

    rng = np.random.default_rng(42)
    remaining_idx = np.arange(len(points))
    facets: list[RoofFacet] = []
    inlier_thresh_m = max(0.20, grid.resolution_m * 0.45)
    min_inliers = max(6, int(round(min_facet_area_m2 / (grid.resolution_m**2))))

    for _ in range(max_facets):
        if len(remaining_idx) < min_inliers:
            break

        sub_pts = points[remaining_idx]
        best_inliers: NDArray[np.bool_] | None = None
        best_count = 0

        for _ in range(80):
            sample_ids = rng.choice(len(sub_pts), size=3, replace=False)
            p0, p1, p2 = sub_pts[sample_ids]
            v1 = p1 - p0
            v2 = p2 - p0
            normal = np.cross(v1, v2)
            if abs(normal[2]) < 1e-5:
                continue
            a = -normal[0] / normal[2]
            b = -normal[1] / normal[2]
            c = float(p0[2] - a * p0[0] - b * p0[1])

            residuals = np.abs(sub_pts[:, 2] - (a * sub_pts[:, 0] + b * sub_pts[:, 1] + c))
            inliers = residuals <= inlier_thresh_m
            count = int(np.sum(inliers))
            if count > best_count:
                best_count = count
                best_inliers = inliers

        if best_inliers is None or best_count < min_inliers:
            break

        inlier_pts = sub_pts[best_inliers]
        a, b, c = _fit_plane_lstsq(inlier_pts)
        tilt_deg, azimuth_deg = _plane_to_tilt_azimuth(a, b)

        hull = MultiPoint(inlier_pts[:, :2].tolist()).convex_hull.buffer(grid.resolution_m * 0.5)
        clipped = hull.intersection(target.polygon)
        sub_polys: list[Polygon] = []
        if isinstance(clipped, Polygon):
            sub_polys.append(clipped)
        elif isinstance(clipped, MultiPolygon):
            sub_polys.extend(p for p in clipped.geoms if isinstance(p, Polygon))

        for sp in sub_polys:
            if sp.area >= min_facet_area_m2:
                facets.append(
                    RoofFacet(
                        facet_id=f"facet-{len(facets) + 1}",
                        polygon=sp,
                        tilt_deg=tilt_deg,
                        azimuth_deg=azimuth_deg,
                        mean_height_m=round(float(np.mean(inlier_pts[:, 2])), 2),
                        plane_coeffs=(a, b, c),
                    )
                )

        remaining_idx = remaining_idx[~best_inliers]

    if not facets:
        mean_h = float(np.median(heights))
        facets.append(
            RoofFacet(
                facet_id="facet-1",
                polygon=target.polygon,
                tilt_deg=0.0,
                azimuth_deg=default_azimuth,
                mean_height_m=round(mean_h, 2),
                plane_coeffs=(0.0, 0.0, mean_h),
            )
        )

    return facets


def build_3d_scene_glb(
    target: OsmBuilding,
    facets: list[RoofFacet],
    neighbors: list[OsmBuilding],
    tree_polygons: list[tuple[Polygon, float]],
    placed_panel_polys: list[tuple[Polygon, RoofFacet]],
) -> bytes:
    """Reconstruct 3D buildings, trees, and placed solar panels as a binary glTF (.glb)."""
    scene = trimesh.Scene()

    # Ground reference disc/box so scene is never empty
    ground = trimesh.creation.box(extents=[110.0, 110.0, 0.2])
    ground.apply_translation([0.0, 0.0, -0.1])
    ground.visual = trimesh.visual.ColorVisuals(mesh=ground, face_colors=[226, 232, 240, 255])
    scene.add_geometry(ground, node_name="ground")

    # Target building base extrusion
    try:
        base_h = max(2.0, min(f.mean_height_m for f in facets))
        target_mesh = trimesh.creation.extrude_polygon(target.polygon, height=base_h)
        target_mesh.visual = trimesh.visual.ColorVisuals(
            mesh=target_mesh,
            face_colors=[225, 228, 232, 255],
        )
        scene.add_geometry(target_mesh, node_name="target_building")
    except Exception:
        pass

    # Neighbor buildings
    for idx, b in enumerate(neighbors):
        try:
            m = trimesh.creation.extrude_polygon(b.polygon, height=max(2.0, b.height_m))
            m.visual = trimesh.visual.ColorVisuals(
                mesh=m,
                face_colors=[170, 178, 188, 255],
            )
            scene.add_geometry(m, node_name=f"neighbor_{idx}")
        except Exception:
            continue

    # Trees as green cones
    for idx, (tpoly, th) in enumerate(tree_polygons):
        try:
            radius = max(1.0, math.sqrt(tpoly.area / math.pi))
            cone = trimesh.creation.cone(radius=radius, height=max(2.0, th))
            cone.apply_translation([tpoly.centroid.x, tpoly.centroid.y, 0.0])
            cone.visual = trimesh.visual.ColorVisuals(
                mesh=cone,
                face_colors=[68, 138, 78, 255],
            )
            scene.add_geometry(cone, node_name=f"tree_{idx}")
        except Exception:
            continue

    # Placed solar panels lifted slightly above the roof plane
    for idx, (ppoly, facet) in enumerate(placed_panel_polys):
        try:
            a, b_coef, c = facet.plane_coeffs
            cx, cy = ppoly.centroid.x, ppoly.centroid.y
            z_roof = a * cx + b_coef * cy + c + 0.15
            pmesh = trimesh.creation.extrude_polygon(ppoly, height=0.05)
            pmesh.apply_translation([0.0, 0.0, z_roof])
            pmesh.visual = trimesh.visual.ColorVisuals(
                mesh=pmesh,
                face_colors=[24, 58, 122, 255],
            )
            scene.add_geometry(pmesh, node_name=f"panel_{idx}")
        except Exception:
            continue

    exported: bytes = scene.export(file_type="glb")  # type: ignore[no-untyped-call]
    return bytes(exported)
