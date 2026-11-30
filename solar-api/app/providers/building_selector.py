"""Smart building dwelling selection heuristics and ranking.

Ensures primary residential dwellings are selected as the target building
rather than small outbuildings, sheds, or detached garages on the same allotment.
"""

from __future__ import annotations

import math
from typing import Any
from shapely.geometry import Polygon

from app.providers.osm_provider import OsmBuilding

# Maximum matching radius in local metric meters from geocode coordinate
HOME_MATCH_MAX_M = 35.0
DEFAULT_BUILDING_HEIGHT_M = 7.5


def select_primary_dwelling(
    candidates: list[tuple[str, Polygon, float, float, str | None]],
    target_building_id: str | None = None,
    max_match_m: float = HOME_MATCH_MAX_M,
) -> tuple[OsmBuilding, list[OsmBuilding]]:
    """Select the primary residential dwelling over sheds/outbuildings on a lot.

    Parameters
    ----------
    candidates : list[tuple[id, polygon, height_m, dist_to_origin, name]]
    target_building_id : optional explicit building ID override
    max_match_m : radius threshold to consider buildings

    Returns
    -------
    (target_building, neighbor_buildings)
    """
    if not candidates:
        placeholder = Polygon([(-5.0, -5.0), (5.0, -5.0), (5.0, 5.0), (-5.0, 5.0)])
        return (
            OsmBuilding(
                osm_id="placeholder-target",
                polygon=placeholder,
                height_m=DEFAULT_BUILDING_HEIGHT_M,
                is_target=True,
            ),
            [],
        )

    # 1. Explicit user selection override
    if target_building_id:
        for idx, (bid, poly, h, _, bname) in enumerate(candidates):
            if bid == target_building_id:
                target = OsmBuilding(osm_id=bid, polygon=poly, height_m=h, is_target=True, name=bname)
                neighbors = [
                    OsmBuilding(osm_id=oid, polygon=p, height_m=oh, is_target=False, name=oname)
                    for j, (oid, p, oh, _, oname) in enumerate(candidates)
                    if j != idx
                ]
                return target, neighbors

    # 2. Filter candidates within distance threshold
    close_candidates = [c for c in candidates if c[3] <= max_match_m]
    if not close_candidates:
        # Fall back to closest candidate even if slightly beyond max_match_m
        candidates_sorted = sorted(candidates, key=lambda item: item[3])
        tid, tpoly, th, _, tname = candidates_sorted[0]
        target = OsmBuilding(osm_id=tid, polygon=tpoly, height_m=th, is_target=True, name=tname)
        neighbors = [
            OsmBuilding(osm_id=oid, polygon=p, height_m=h, is_target=False, name=oname)
            for oid, p, h, _, oname in candidates_sorted[1:]
        ]
        return target, neighbors

    # 3. Identify if any significant dwelling exists on the lot (area >= 65 m²)
    max_area = max(float(c[1].area) for c in close_candidates)
    has_large_dwelling = max_area >= 65.0

    def score_candidate(item: tuple[str, Polygon, float, float, str | None]) -> float:
        _fid, poly, _h, dist, _name = item
        area = float(poly.area)

        # Heavily penalize auxiliary sheds (< 45 m²) when a primary dwelling is present
        if has_large_dwelling and area < 45.0:
            area_score = -50.0
        else:
            area_score = math.log(max(area, 1.0)) * 4.5

        dist_penalty = dist * 0.85
        contains_bonus = 15.0 if dist == 0.0 else 0.0
        return area_score - dist_penalty + contains_bonus

    best_candidate = max(close_candidates, key=score_candidate)
    tid, tpoly, th, _, tname = best_candidate

    target = OsmBuilding(osm_id=tid, polygon=tpoly, height_m=th, is_target=True, name=tname)
    neighbors = [
        OsmBuilding(osm_id=oid, polygon=p, height_m=h, is_target=False, name=oname)
        for oid, p, h, _, oname in candidates
        if oid != tid
    ]

    return target, neighbors
