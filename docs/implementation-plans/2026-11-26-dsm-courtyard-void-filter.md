# Implementation Plan: Automatic DSM Elevation & Edge Thresholding Filter for Rooftop Courtyards & Voids

**Date:** 2026-11-26  
**Status:** Pending User Approval  
**Workspace:** `solar-api/` (Backend service) & `solar-web/` (Visualization updates)  
**Target Capability:** Automatic detection and exclusion of unmapped interior courtyards, lightwells, and large rooftop voids directly from Digital Surface Model (DSM / nDSM) elevation rasters without requiring manual user tracing.

---

## 1. Existing Implementation Analysis
- In `solar-api/app/providers/dsm_provider.py`, `LocalElevationGrid` stores `dsm`, `dtm`, and `ndsm` (normalized Digital Surface Model = DSM - DTM, representing heights above ground level).
- In `solar-api/app/services/height_analysis.py`, `analyze_heights` extracts heights inside the building polygon, but primarily computes target building eaves, peak, and neighborhood percentiles (`np.percentile(heights, 95)`). It does not perform spatial segmentation of negative elevation anomalies (holes/courtyards).
- In `solar-api/app/services/roof_planes.py`, RANSAC plane fitting takes inlier points and computes `hull = MultiPoint(inlier_pts).convex_hull`. Because `convex_hull` of a ring or donut closes the hole, a hollow building's roof plane inadvertently fills in the central void.
- In `solar-api/app/services/usable_area.py`, pixel-by-pixel obstruction checking (`abs(ndsm - plane_z) > 0.45`) exists, but does not extract clean, continuous geometric polygon boundaries for courtyards or reflect them in the building's GeoJSON structure.

---

## 2. Problem Definition & Desired Outcome
Provide automated, robust detection of internal courtyards, lightwells, and deep depressions from elevation grids when OSM vector data lacks interior hole definitions (as seen in Adelaide University Village):
1. **Automated Void Detection**: Detect continuous regions inside the building perimeter that sit significantly below the roof deck baseline ($Z_{\text{roof\_deck}} - Z_{\text{pixel}} \ge 2.0\text{ m}$).
2. **Spatial Geometry Extraction**: Convert raster void masks into clean, simplified Shapely `Polygon` interior rings using morphological filtering and boundary contour tracing.
3. **Seamless Pipeline Integration**:
   - Carve the detected void(s) from `target.polygon` before roof facet detection and panel optimization.
   - Ensure `RoofFacet` and `UsableFacet` geometries inherit the carved interior rings.
   - Prevent `convex_hull` from bridging across detected courtyards.
4. **GeoJSON & 3D Visualization**:
   - Output the carved building polygon (with interior rings) in `geojson.buildings`.
   - Expose detected voids in API response metadata (`detected_voids`: count, area, mean depth).
   - Three.js 3D viewer will extrude the building with the physical central courtyard walls.

---

## 3. Dependency & File Inspection
### Files to Create:
- `solar-api/app/services/dsm_void_detector.py`: Dedicated service module implementing elevation percentile thresholding, morphological filtering, and contour polygonization.
- `solar-api/tests/test_dsm_void_detector.py`: Unit tests with synthetic elevation rasters containing donut-shaped buildings, verifying 100% accurate hole extraction and panel exclusion.

### Files to Modify:
- `solar-api/app/api/routes.py`: Connect `detect_dsm_voids` into `_execute_pipeline` when `grid` is present.
- `solar-api/app/services/roof_planes.py`: Ensure RANSAC facet clipping intersects with the carved polygon containing holes rather than filling with a convex hull.
- `solar-api/app/schemas/solar.py`: Add optional `detected_voids` diagnostic metadata to `HeightAnalysisResult` or `AnalyzeResponseData`.

---

## 4. Impact Analysis
- **Non-Breaking**: When no elevation grid is present (`osm_fallback` mode without GeoTIFF), the pipeline operates normally. When an elevation grid is present, it dramatically improves CAD accuracy by eliminating false-positive panels over courtyards.
- **Performance**: Elevation raster masking over typical building bounds ($20\text{m} \times 20\text{m}$ to $100\text{m} \times 100\text{m}$, $\sim 400 - 10,000$ cells) takes $< 15\text{ ms}$ using vectorized NumPy and SciPy.
- **Robustness**: Minimum area threshold ($\ge 6\text{ m}^2$) ensures small vents, pipes, or skylights are not mistaken for full courtyards, while still flagging large architectural voids.

---

## 5. Cross-Tier Specification

### A. Mathematical & Algorithmic Design
$$\text{For all pixels } (x, y) \in \text{Target Building Polygon}:$$
1. **Roof Deck Baseline ($Z_{\text{deck}}$)**:
   $$Z_{\text{deck}} = \text{Percentile}_{85}(\text{nDSM}[(x, y) \in \mathcal{P}_{\text{bldg}}])$$
2. **Depression Criterion**:
   $$\text{Mask}(y, x) = \begin{cases} 1 & \text{if } Z_{\text{deck}} - \text{nDSM}[y, x] \ge \Delta Z_{\text{threshold}} \quad (\Delta Z = 2.0\text{ m}) \\ 0 & \text{otherwise} \end{cases}$$
3. **Morphological Filtering**:
   Apply binary opening with a $3 \times 3$ kernel to suppress isolated noise pixels and bridge minor raster gaps.
4. **Connected Component Contours**:
   Trace continuous connected components $\ge 6.0\text{ m}^2$. Convert outer contours to Shapely Polygons.
5. **Interior Verification**:
   Verify each candidate void polygon $\mathcal{V}_i$ is strictly inside the outer boundary of $\mathcal{P}_{\text{bldg}}$ (distance to exterior $> 1.0\text{ m}$).
6. **Boolean Carve**:
   $$\mathcal{P}_{\text{carved}} = \mathcal{P}_{\text{bldg}} \setminus \bigcup_{i} \mathcal{V}_i$$

---

## 6. Phased Implementation Roadmap

### Phase 1: Service Implementation (`dsm_void_detector.py`)
- Implement `detect_dsm_voids(target_poly: Polygon, grid: LocalElevationGrid, min_area_m2: float = 6.0, depth_thresh_m: float = 2.0) -> list[Polygon]`.
- Implement morphological opening and vectorization via `scipy.ndimage` and `shapely`.
- Implement `carve_building_voids(target: OsmBuilding, grid: LocalElevationGrid) -> tuple[OsmBuilding, list[Polygon]]`.

### Phase 2: Pipeline Integration (`routes.py` & `roof_planes.py`)
- Hook `carve_building_voids` into `_execute_pipeline` immediately after `load_elevation_grid`.
- Update `detect_roof_facets` to preserve carved polygon boundaries.
- Add void metrics to API response.

### Phase 3: Unit Testing & Physical Verification
- Create `tests/test_dsm_void_detector.py` with synthetic $30\text{m} \times 30\text{m}$ building with a $12\text{m} \times 8\text{m}$ central courtyard.
- Verify that `detect_dsm_voids` extracts the exact courtyard dimensions.
- Verify end-to-end that total panel count decreases proportionally and zero panels intersect the courtyard.
- Run `pytest` across all test suites.

---

## 7. Acceptance Criteria
- [ ] Synthetic building with a central courtyard has the courtyard automatically detected from its DSM raster.
- [ ] Detected courtyard is carved out of the building polygon as a Shapely interior ring (`hole`).
- [ ] Zero solar panels are placed within the detected courtyard or its setback buffer.
- [ ] Buildings without courtyards (flat solid roofs) are left 100% unmodified.
- [ ] All automated tests pass with exit code 0.
