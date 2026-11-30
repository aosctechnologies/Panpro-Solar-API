# Implementation Plan: Interactive Roof Boundary Editor & Precise Footprint Alignment

**Date**: 2026-11-30  
**Status**: DRAFT / PENDING APPROVAL  
**Scope**: Frontend (`solar-web`) and Backend (`solar-api`)  
**Objective**: Enable solar designers and users to achieve 100% accurate roof mapping by providing both automated multi-source footprint selection and an interactive on-map roof polygon editor with instant recalculation.

---

## 1. Existing Implementation Analysis
- **Backend Flow**:
  1. `pipeline_runner.py` executes `fetch_osm_buildings()`, which sequentially checks `fetch_ml_buildings()` (Tier 1), `fetch_au_buildings()` (Tier 2), and `fetch_openfreemap_buildings()` (Tier 3).
  2. The chosen target building geometry is converted into local UTM meters, analyzed for roof slopes/facets, buffered for setbacks (`usable_area`), and populated with solar panel modules (`panel_packer.py`).
  3. `AnalyzeRequest` in `solar.py` currently accepts `exclusion_polygons` but does not accept a `custom_footprint` parameter.
- **Frontend Flow**:
  1. `SiteInputPanel.tsx` collects address/coordinates and triggers `fetchSolarQuote()` in `solarClient.ts`.
  2. `Map2DViewer.tsx` renders GeoJSON layers (`buildings`, `roof_facets`, `usable_area`, `panels`) onto a MapLibre GL map over high-resolution aerial imagery (`ACTmapi 75mm Aerial` or `Esri World Imagery`).
  3. When an automated footprint is incomplete (e.g., omitting the eastern wing of 23 Kinkead St or slightly bleeding over eaves), the user has no direct UI mechanism to adjust, nudge, or complete the roof outline.

---

## 2. Problem Definition & Desired Outcome
- **Problem**:
  Automated satellite and cadastral databases have inherent imperfections:
  - Microsoft Global ML can under-segment complex roofs (e.g., segmenting only the 79.9 m² L-wing while omitting the 40 m² eastern wing at 23 Kinkead St) and bleed past eaves into garden paths.
  - State cadastral surveys can have datum shifts or unmapped extensions.
- **Desired Outcome**:
  1. **Backend Custom Footprint Support**: `AnalyzeRequest` & `QuoteRequest` accept `custom_footprint: list[list[float]]` (WGS84 `[[lon, lat], ...]`). When provided, the pipeline prioritizes the exact user-verified footprint, recomputing facet orientation, setbacks, and panel packing.
  2. **Multi-Source Footprint Alternative**: The backend includes both the primary target and alternative candidate footprints (e.g. Cadastral Survey vs Satellite ML) in the response metadata so the frontend can offer 1-click footprint switching.
  3. **Interactive On-Map Roof Boundary Editor**:
     - A toolbar button `✏️ Edit Roof` in `Map2DViewer.tsx`.
     - Draggable vertex handles at each corner of the building polygon.
     - Midpoint handles allowing the user to click and split edges to add new corners (e.g. stretching over the eastern wing).
     - Directional nudge controls (or drag-to-translate) to correct datum shifts in seconds.
     - `Apply & Recalculate` button that updates the quote with instant feedback.
     - `Reset to Auto` button that restores the default database footprint.

---

## 3. Dependency & File Inspection
### Backend (`solar-api`)
- `app/schemas/solar.py`: Add `custom_footprint: list[list[float]] | None` to `AnalyzeRequest` and `QuoteRequest`. Add `alternate_footprints` to response metadata.
- `app/services/pipeline_runner.py`: Inject `custom_footprint` directly into `target` building initialization when supplied.
- `app/providers/osm_provider.py`: Return candidate footprints from both ML and state cadastres for user toggle.
- `tests/test_solar_api.py`: Add tests for custom footprint processing.

### Frontend (`solar-web`)
- `src/api/solarClient.ts`: Pass `custom_footprint` in `SolarQuoteRequest`.
- `src/components/Map2DViewer.tsx`: Implement vertex-editing mode, midpoint insertion, translation nudges, and Save/Cancel controls.
- `src/components/Map2DViewer.test.tsx` (or new test): Vitest unit tests verifying vertex manipulation and recalculation callback.

---

## 4. Impact Analysis
- **Upstream & Downstream**:
  - Non-breaking addition: If `custom_footprint` is omitted, the API behaves identically to current automated flow.
  - When `custom_footprint` is provided, 3D mesh GLB generation, facet slope estimation, shading analysis, usable area buffers, and BOM calculations all operate on the exact user-drawn polygon.
- **Performance**: Zero overhead when not in editing mode. In editing mode, recalculation takes ~300ms locally.

---

## 5. Cross-Tier Specification

### Backend API Contract
```typescript
interface SolarQuoteRequest {
  lat?: number;
  lon?: number;
  address?: string;
  dsm_id?: string;
  custom_footprint?: [number, number][]; // [[lon, lat], [lon, lat], ...]
}
```

```python
# app/services/pipeline_runner.py
if req.custom_footprint and len(req.custom_footprint) >= 3:
    local_pts = [frame.lonlat_to_local(pt[0], pt[1]) for pt in req.custom_footprint]
    if local_pts[0] != local_pts[-1]:
        local_pts.append(local_pts[0])
    custom_poly = ShapelyPolygon(local_pts)
    if custom_poly.is_valid and custom_poly.area >= 4.0:
        target = OsmBuilding(
            osm_id="user-custom-footprint",
            polygon=custom_poly,
            height_m=DEFAULT_BUILDING_HEIGHT_M,
            is_target=True,
            name=resolved_building_name,
        )
```

### Frontend State & Workflow
1. User views initial site analysis.
2. User clicks `✏️ Edit Roof` in the 2D viewer toolbar.
3. MapLibre renders interactive vertex circles at each coordinate.
4. User drags corner handles to match visible eaves, clicks '+' midpoint to envelope the eastern wing, or uses arrow buttons to nudge the polygon.
5. User clicks `Save & Recalculate`.
6. Frontend dispatches `fetchSolarQuote({ ...lastReq, custom_footprint: editedCoords })`.
7. Solar panel layout, usable area, and financial yield instantly update to cover the full, accurate roof.

---

## 6. Security & Performance Implications
- **Input Validation**: `custom_footprint` strictly validated via Pydantic & Shapely:
  - Must have $\ge 3$ vertices.
  - Coordinate bounds check: longitude $\in [-180, 180]$, latitude $\in [-90, 90]$.
  - Shapely `make_valid` eliminates self-intersecting bowties.
  - Minimum surface area constraint ($\ge 4\text{ m}^2$) and maximum footprint constraint ($\le 50,000\text{ m}^2$).
- **No Heavy External Libs**: Implemented with clean, lightweight native SVG/MapLibre markers to keep client bundle size minimal.

---

## 7. Edge Cases & Failure Scenarios
1. **Self-Intersecting Polygon**: If the user drags vertices into a bowtie shape, `make_valid()` or frontend validation alerts the user and prevents invalid submissions.
2. **Clockwise vs Counter-Clockwise**: Handled automatically by Shapely geometry orientation normalization.
3. **Reset State**: Clicking `Reset to Auto` clears `custom_footprint` and restores default pipeline results.

---

## 8. Phased Implementation Roadmap

### Phase 1: Backend API Custom Footprint Support
- Update `AnalyzeRequest` & `QuoteRequest` schemas in `solar-api/app/schemas/solar.py`.
- Update `pipeline_runner.py` to prioritize `custom_footprint` when present.
- Add unit tests in `solar-api/tests/test_solar_api.py` verifying custom footprint area, usable area, and panel placement.

### Phase 2: Frontend Interactive Roof Editor UI
- Add `custom_footprint` property to `SolarQuoteRequest` in `solar-web/src/api/solarClient.ts`.
- In `solar-web/src/components/Map2DViewer.tsx`:
  - Add `✏️ Edit Roof` toggle to the top toolbar.
  - Add interactive vertex drag handles and edge midpoint insert handles.
  - Add `Save & Recalculate` and `Cancel` floating action bar.
- Update `solar-web/src/App.tsx` to handle custom footprint recalculation.

### Phase 3: Testing & End-to-End Verification
- Run backend pytest suite (`pytest solar-api/tests`).
- Run frontend vitest suite (`npm test -- --run`).
- Verify in browser: load 23 Kinkead Street, adjust boundary to cover both the L-wing and eastern wing, and verify panels pack across both sections.

---

## 9. Acceptance Criteria
- [ ] User can click `✏️ Edit Roof` in the 2D Heatmap viewer.
- [ ] Dragging vertices or inserting new points adjusts the rendered polygon in real time over the aerial map.
- [ ] Clicking `Save & Recalculate` triggers the backend API with the custom geometry.
- [ ] The full house roof (including the eastern wing) is covered, with solar panels generated across the updated surface.
- [ ] All automated tests pass with 0 errors.

---

## 10. Testing & Validation Procedures
1. `pytest solar-api/tests`: Run 28+ unit and integration tests.
2. `npm.cmd --prefix solar-web test -- --run`: Run Vitest component tests.
3. Live test: POST `/v1/solar/quote` with `custom_footprint` encompassing both wings of 23 Kinkead Street; confirm area expands from ~80 m² to ~120 m² and panel count increases.
