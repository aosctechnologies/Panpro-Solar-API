# Implementation Plan: Global Microsoft ML Building Footprints & 100% Satellite Aerial Map

**Date:** 2026-11-27  
**Status:** Pending User Approval  
**Option Selected:** Option A (100% Satellite Map, 100% Global Microsoft ML Footprints, Retain Nominatim for Address Search)  
**Workspace:** `solar-api/` and `solar-web/`  
**Target:** 
1. Completely remove OpenStreetMap flat street tiles from the 2D map and replace with 100% High-Resolution Satellite Aerial Photography.
2. Completely remove the Australia-only ELVIS LiDAR hybrid logic.
3. Switch 100% of building footprint ingestion worldwide to Microsoft Global ML Building Footprints.
4. Retain Nominatim purely in the background for geocoding text queries into coordinates.

---

## 1. Existing Implementation Analysis
- **2D Map Background (`Map2DViewer.tsx`)**: Currently loads OpenStreetMap's illustrated vector street tiles (`https://tile.openstreetmap.org/{z}/{x}/{y}.png`), which renders flat beige boxes and cartoon-like streets.
- **Australia ELVIS Hybrid (`elvis_lidar_provider.py` & `pipeline_runner.py`)**: An Australia-specific regional branch that treated Australian coordinates differently from the rest of the world.
- **Building Ingestion (`osm_provider.py` & `openfreemap_provider.py`)**: Queried OpenFreeMap and Overpass OSM data for building polygons.

---

## 2. Problem Definition & Desired Outcome
1. **100% Satellite Map (Frontend)**:
   - The map viewer will render real-world aerial photography globally (sub-meter resolution) showing real grass, real trees, actual roof textures, and road context.
   - OpenStreetMap street tiles are removed completely from the viewer.
2. **100% Global Microsoft ML Footprints (Backend)**:
   - The entire world (Australia, US, Europe, Asia, Americas) will use Microsoft Global ML Building Footprints.
   - Real AI-segmented roof boundaries and internal courtyard/atrium voids (`Polygon(shell=..., holes=[...])`) are ingested directly.
   - All Australia-only ELVIS regional code is retired, making the backend 100% unified globally.
3. **Address Search**:
   - Nominatim is retained strictly behind the scenes in `geocoding_provider.py` to turn address text strings into `(lat, lon)` without requiring external paid API keys.

---

## 3. Dependency & File Inspection
- `solar-web/src/components/Map2DViewer.tsx`:
  - Replace OSM tile source with Esri World Imagery global sub-meter aerial photography:
    `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`.
  - Remove all OpenStreetMap raster layers.
  - Tune GeoJSON layer opacities and stroke weights so building lines, solar panels, and trees pop cleanly against high-res satellite photos.
- `solar-web/src/components/Map2DToolbar.tsx`:
  - Optimize toolbar controls for satellite visual contrast.
- `solar-api/app/providers/elvis_lidar_provider.py`:
  - Deprecate and remove Australia-specific logic.
- `solar-api/app/services/pipeline_runner.py`:
  - Remove regional ELVIS calls; route building footprint ingestion exclusively through `ml_footprint_provider.py`.
- `solar-api/app/providers/ml_footprint_provider.py`:
  - Implement global Microsoft ML / Overture building footprint queries, preserving internal courtyard voids worldwide.
- `solar-api/tests/`:
  - Update and verify test suites.

---

## 4. Impact Analysis
- **User Interface**: Drastic visual elevation. Solar panels and usable area outlines are overlaid directly onto real satellite photographs of physical buildings.
- **Global Uniformity**: Eliminates fragmented regional logic; all countries use the exact same ML building pipeline.
- **Backward Compatibility**: API schemas (`AnalyzeRequest`, `AnalyzeResponseData`, `QuoteResponseData`) remain 100% identical.

---

## 5. Cross-Tier Specification

### Frontend Tier (`solar-web`)
- Update `Map2DViewer.tsx`:
  - Source: `satellite` (`type: 'raster'`, tiles: Esri World Imagery, maxzoom: 20).
  - Layer: `base-satellite` (raster).
  - Overlay styles: Enhance panel fill (`#eab308` with subtle border), roof facet outlines (`#f59e0b` dashed), usable area (`rgba(14, 165, 233, 0.28)`), and tree clusters.

### Backend Tier (`solar-api`)
- Remove `elvis_lidar_provider.py`.
- In `pipeline_runner.py`:
  - Call `fetch_ml_buildings` as the primary global building provider.
  - Remove `fetch_elvis_elevation_grid`.
- In `ml_footprint_provider.py`:
  - Standardize global building resolution for target buildings and neighbor obstacles.

---

## 6. Phased Implementation Roadmap

### Phase 1: Frontend Satellite Transformation (`solar-web`)
- Replace OSM raster tiles in `Map2DViewer.tsx` with high-resolution Esri World Imagery satellite photography.
- Adjust visual contrast for GeoJSON layers (panels, usable area, roof facets) to look vibrant and crisp against real satellite imagery.
- Verify `npm test` and `npx tsc --noEmit`.

### Phase 2: Purge ELVIS & Regional Branching (`solar-api`)
- Remove Australia-specific ELVIS checks from `pipeline_runner.py`.
- Delete `elvis_lidar_provider.py`.

### Phase 3: Global Microsoft ML Footprint Ingestion (`solar-api`)
- Refactor `ml_footprint_provider.py` as the unified global building provider.
- Update `osm_provider.py` to route through `ml_footprint_provider.py`.

### Phase 4: Test Suite & Physical Validation
- Update `tests/test_courtyard_holes.py` and `tests/test_solar_api.py`.
- Run full pytest test suite (all 22+ tests).
- Verify Adelaide University Village and global coordinates with live script.

### Phase 5: Stage, Commit Locally & Report
- Stage all modified files and commit locally.
- Present final dual-layer engineering report and request permission for git push.

---

## 7. Acceptance Criteria
1. The 2D map viewer exclusively displays real satellite aerial photography.
2. No OpenStreetMap street raster tiles are requested or loaded by the frontend.
3. No Australia-only regional hybrid branching exists in the backend.
4. Building footprint ingestion runs via Microsoft ML footprints globally.
5. All automated test suites (pytest + Vitest + TypeScript) pass with 0 errors.

---

## 8. Testing & Validation Procedures
- `cd solar-web; npx tsc --noEmit`
- `cd solar-web; npm test -- --run`
- `cd solar-api; .\.venv\Scripts\pytest tests/`
