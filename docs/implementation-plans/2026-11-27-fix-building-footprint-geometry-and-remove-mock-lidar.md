# Implementation Plan: Fix Building Footprint Geometry & Remove Mock Data

**Date:** 2026-11-27  
**Status:** Pending User Approval  
**Workspace:** `solar-api/` and `solar-web/`  
**Target:** Eliminate the oversized building footprint bug, purge hardcoded mock data (`_CURATED_ML_FOOTPRINTS` and `_AU_REFERENCE_SITES`), and restore authentic OpenFreeMap/OSM building geometries so solar panels never spill over public roads or neighboring properties.

---

## 1. Existing Implementation Analysis
- In commit `4e70c82`, `solar-api/app/providers/ml_footprint_provider.py` introduced a hardcoded mock footprint `_CURATED_ML_FOOTPRINTS` containing an oversized bounding box ($61.4\text{m} \times 45.8\text{m}$, area $2,336\text{ m}^2$) for Adelaide University Village (`ms-au-adelaide-univ-village`).
- In `solar-api/app/providers/osm_provider.py:fetch_osm_buildings`, `fetch_ml_buildings` was given top priority. Whenever a user requests Adelaide University Village, this oversized mock polygon is returned instead of real data.
- In `solar-api/app/providers/elvis_lidar_provider.py`, `_AU_REFERENCE_SITES` hardcoded the same oversized box `(-30m, -22m, 30m, 22m)` and synthesized a flat fake grid (`np.full(..., 30.0)`).
- **Consequence**: As shown in user screenshots, the building roof facet, usable area, and solar panels expand past the real property line into Grote Street (public road) and the western car park, placing 507 solar panels over thin air.

---

## 2. Problem Definition & Desired Outcome
1. **Rule 10 Compliance (Production-Ready Code & Real Data Only)**:
   - Purge all fabricated mock footprints (`_CURATED_ML_FOOTPRINTS`) and synthetic elevation sites (`_AU_REFERENCE_SITES`).
   - Never invent or hardcode building coordinates or synthetic elevation grids.
2. **Authentic Vector Boundaries**:
   - Allow `osm_provider.py` to ingest real vector geometries directly from OpenFreeMap and Overpass.
   - For Adelaide University Village, the real roof bounds are `[-20.04m, +20.86m]` by `[-17.92m, +18.53m]` (area $\approx 1,234.12\text{ m}^2$).
   - The building will sit strictly within its real perimeter, leaving Grote Street, adjacent roads, and neighboring car parks 100% clean.
3. **Authentic Elevation & Keep-Out Handling**:
   - `dsm_void_detector` should only operate on genuine uploaded DSM rasters or verified elevation feeds.
   - Retain the interactive frontend Keep-Out tool in `solar-web` (`Map2DToolbar.tsx`) so users can draw custom CAD exclusion zones over rooftop obstacles.

---

## 3. Dependency & File Inspection
- `solar-api/app/providers/ml_footprint_provider.py`: Remove hardcoded `_CURATED_ML_FOOTPRINTS` mock data.
- `solar-api/app/providers/osm_provider.py`: Remove hardcoded priority override; route queries directly to real OpenFreeMap and Overpass providers.
- `solar-api/app/providers/elvis_lidar_provider.py`: Remove `_AU_REFERENCE_SITES` synthetic grid generation; ensure elevation functions return `None` unless a real elevation raster source is configured.
- `solar-api/app/services/pipeline_runner.py`: Ensure void carving only runs when a non-trivial elevation grid is present.
- `solar-api/tests/test_courtyard_holes.py`: Ensure test assertions validate generic Multipolygon relations and setbacks without relying on hardcoded mock coordinates.

---

## 4. Impact Analysis
- **Solar Panel Placement Accuracy**: The panel array for Adelaide University Village will sit completely on the physical roof deck, eliminating all floating panels from Grote Street.
- **Estimated Panel Count**: Decreases from 507 panels (which included road and car park) to the authentic capacity of $\sim 270$ panels matching the real $1,234\text{ m}^2$ roof deck.
- **API Contracts**: Unchanged. `/v1/solar/analyze` and `/v1/solar/quote` return the same schema envelopes.

---

## 5. Cross-Tier Specification
- **Backend (`solar-api`)**:
  - Clean `ml_footprint_provider.py` and `elvis_lidar_provider.py` of mock dictionaries.
  - Standardize `fetch_osm_buildings` in `osm_provider.py` to query OpenFreeMap first, Overpass second, and graceful placeholder third.
- **Frontend (`solar-web`)**:
  - No changes required. The map viewer and 3D viewer will immediately render the true, properly bounded polygon from the corrected backend response.

---

## 6. Security & Performance Implications
- Eliminates unnecessary distance loops over static mock arrays.
- Eliminates raster synthesis overhead for flat fake grids.
- Zero secrets or sensitive data involved.

---

## 7. Edge Cases & Failure Scenarios
- **Building not in OpenFreeMap**: Falls back gracefully to Overpass API.
- **Overpass API timeout/offline**: Falls back to the clean origin-centered bounding box placeholder without crashing.
- **Sites outside Australia**: Handled gracefully without invoking ELVIS provider.

---

## 8. Phased Implementation Roadmap

### Phase 1: Clean `ml_footprint_provider.py` & `osm_provider.py`
- Remove `_CURATED_ML_FOOTPRINTS` dictionary containing fake coordinates.
- Ensure `fetch_ml_buildings` only returns real polygons if a real satellite ML provider is queried.
- Ensure `fetch_osm_buildings` in `osm_provider.py` queries `fetch_openfreemap_buildings` as the primary live vector source, followed by Overpass.

### Phase 2: Clean `elvis_lidar_provider.py` & `pipeline_runner.py`
- Remove `_AU_REFERENCE_SITES` and `_synthesize_reference_elevation_grid` from `elvis_lidar_provider.py`.
- Ensure `fetch_elvis_elevation_grid` returns `None` unless authentic GeoTIFF/WCS data is fetched.
- Verify `pipeline_runner.py` handles `grid is None` gracefully without carving artificial voids.

### Phase 3: Test Suite Verification
- Verify `test_courtyard_holes.py` and `test_solar_api.py` in `solar-api/`.
- Verify `solar-web/` Vitest suite and TypeScript compilation (`tsc --noEmit`).

### Phase 4: Local Inspection & Validation
- Run a live test for Adelaide University Village coordinates (`-34.92878, 138.59113`) to verify:
  1. Footprint bounds: `[-20.0m, +20.8m]` and area $\approx 1,234\text{ m}^2$.
  2. Grote Street (East) is completely clear of panels.
  3. Western car park is completely clear of panels.

---

## 9. Acceptance Criteria
1. The roof facet and usable area stay strictly within the real building boundaries ($40.9\text{m} \times 36.5\text{m}$).
2. No solar panels are placed over Grote Street or adjacent parking lots.
3. No hardcoded mock coordinates or synthetic elevation grids exist in the codebase.
4. All automated tests pass with 0 errors.

---

## 10. Testing & Validation Procedures
- `cd solar-api; .\.venv\Scripts\pytest tests/`
- `cd solar-web; npx tsc --noEmit`
- `cd solar-web; npm test -- --run`
