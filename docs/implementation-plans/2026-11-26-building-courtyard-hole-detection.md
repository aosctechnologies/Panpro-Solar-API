# Implementation Plan: Building Courtyard & Interior Void Detection

**Date:** 2026-11-26  
**Status:** Pending User Approval  
**Workspace:** `solar-api/` and `solar-web/`  
**Target Site:** Adelaide University Village, Morney St / Grote St, Adelaide, Australia (`-34.92878, 138.59113`)

---

## 1. Existing Implementation Analysis
When analyzing buildings with central courtyards, lightwells, or atriums (such as Adelaide University Village):
- In `solar-api/app/providers/openfreemap_provider.py`, lines 107–112, the MVT decoder parses only `raw_coords[0]` (the outer shell) and discards `raw_coords[1:]` (the interior rings/holes).
- In `solar-api/app/providers/osm_provider.py`, line 69, the Overpass parser only processes elements of `type="way"`, ignoring OSM `type="relation"` with `type="multipolygon"` where courtyard voids are tagged with `role="inner"`.
- Consequently, the Shapely `Polygon` for the target building is constructed as a solid bounding polygon without interior rings: `Polygon(shell, holes=[])`.
- In `usable_area.py` and `panel_optimizer.py`, the algorithm packs solar panels across the entire solid area, resulting in solar panels floating over the open central courtyard.

---

## 2. Problem Definition & Desired Outcome
Enable proper ingestion, geometric representation, and solar optimization for donut-shaped buildings with internal courtyards and lightwells:
1. **Preserve Interior Rings in MVT Decoder (`openfreemap_provider.py`)**:
   - Extract both `shell = raw_coords[0]` and `holes = raw_coords[1:]`.
   - Construct `Polygon(shell=local_shell, holes=local_holes)`.
2. **Support Multipolygon Relations in Overpass Parser (`osm_provider.py`)**:
   - Include `relation["building"]` in Overpass queries.
   - Assemble `role="outer"` ways into shells and `role="inner"` ways into holes.
3. **Setback & Packing Verification**:
   - Verify that `poly.buffer(-setback_m)` contracts the outer shell and dilates the inner hole, preserving the courtyard keep-out.
   - Verify that `panel_optimizer.py` tests `usable_polygon.contains(candidate_panel)`, rejecting any panel that intersects or falls inside the courtyard.
4. **GeoJSON & 3D glTF Mesh Verification**:
   - Ensure the 2D GeoJSON outputs a `Polygon` with coordinate array `[shell, hole_1, ...]`.
   - Ensure `build_3d_scene_glb` triangulates the polygon with internal walls.

---

## 3. Dependency & File Inspection
### Affected Files in `solar-api/`:
- `app/providers/openfreemap_provider.py`: Update `_decode_tile_buildings` to extract interior rings for both `Polygon` and `MultiPolygon` geometries.
- `app/providers/osm_provider.py`: Update Overpass query to include relations, and update `parse_overpass_buildings` to handle `relation` multipolygons with inner/outer roles.
- `app/services/usable_area.py`: Ensure valid handling of polygons with holes when applying fire setbacks and obstacle masks.
- `app/services/roof_planes.py`: Ensure flat and pitched facets retain interior rings.
- `tests/test_courtyard_holes.py`: **New Test** — Unit test with mock MVT tile / OSM building containing an interior hole, verifying that the courtyard is excluded from usable area and panel count.

---

## 4. Impact Analysis
- **Non-Breaking Change**: Enhances geospatial accuracy. Solid buildings without holes are completely unaffected.
- **Performance**: Negligible overhead (decoding MVT interior rings takes $< 1\text{ ms}$).

---

## 5. Cross-Tier Specification
- **Backend API (`solar-api`)**:
  - `GeoJSON` Feature for `buildings`, `usable_area`, and `roof_facets` will include the inner ring coordinates.
  - `total_usable_area_m2`, `total_panels`, and `total_capacity_kwp` will reflect the true rooftop surface (excluding the courtyard).
- **Frontend (`solar-web`)**:
  - MapLibre GL natively renders polygons with holes (cutout transparent void).
  - Three.js `.glb` loader renders the extruded building with the open courtyard in the center.

---

## 6. Security & Performance Implications
- Prevents invalid or structurally impossible solar quotations (placing heavy racking/panels where there is no physical roof).
- Validates all hole polygons with `poly.is_valid` and `.buffer(0)` to prevent topology self-intersections.

---

## 7. Edge Cases & Failure Scenarios
- Multiple internal atriums (e.g. 2 or 3 separate lightwells): Handled cleanly via `holes=[hole_1, hole_2, ...]`.
- Invalid/degenerate hole geometries (e.g., hole larger than shell or self-intersecting): Sanitized using Shapely `make_valid` / `.buffer(0)`.
- Tiny ventilation shafts ($< 1\text{ m}^2$): Filtered out if area is below minimum threshold to prevent geometric noise.

---

## 8. Phased Implementation Roadmap
- **Phase 1 — MVT Inner Ring Ingestion (`openfreemap_provider.py`)**:
  - Update `_decode_tile_buildings` to preserve all interior rings as holes in Shapely `Polygon`.
- **Phase 2 — OSM Overpass Multipolygon Parser (`osm_provider.py`)**:
  - Add `relation["building"]` query and assemble outer/inner ways.
- **Phase 3 — Usable Area & Panel Optimizer Verification**:
  - Verify setback buffering (`.buffer(-setback_m)`) on polygons with holes and ensure candidate panels inside holes are rejected.
- **Phase 4 — 3D glTF Mesh & GeoJSON Pipeline**:
  - Confirm `trimesh.creation.extrude_polygon` and WGS84 GeoJSON serialization preserve the courtyard void.
- **Phase 5 — Testing & Physical Verification**:
  - Run test against Adelaide University Village coordinates (`-34.92878, 138.59113`) to verify the central courtyard is empty.
  - Run pytest suite in `solar-api`.

---

## 9. Acceptance Criteria
- [ ] Buildings with courtyards/holes retain their interior cutouts in `OsmBuilding.polygon`.
- [ ] 2D Map in `solar-web` displays the building with an empty central courtyard.
- [ ] 3D `.glb` model has an open courtyard atrium in the center.
- [ ] 0 panels are placed inside the central void.
- [ ] All automated tests pass with exit code 0.

---

## 10. Testing & Validation Procedures
- `pytest tests/test_courtyard_holes.py` in `solar-api`
- End-to-end API test calling `POST /v1/solar/quote` for Adelaide University Village coordinates.
