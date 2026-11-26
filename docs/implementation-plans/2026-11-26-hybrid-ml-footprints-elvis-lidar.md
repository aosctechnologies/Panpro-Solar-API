# Implementation Plan: Hybrid Precision Footprints (Microsoft ML) & Automated Government LiDAR (ELVIS Australia)

**Date:** 2026-11-26  
**Status:** Pending User Approval  
**Workspace:** `solar-api/` and `solar-web/`  
**Target Capability:** Eliminate false-positive solar panel placement over rooftop courtyards, lightwells, and unmapped voids globally using Microsoft ML Building Footprints, combined with automated Australian Government LiDAR (ELVIS 1m DSM) fetching.

---

## 1. Problem Statement & Architecture Goal

In `osm_fallback` mode without a user-uploaded DSM raster, our system relies on OpenStreetMap footprints. Volunteer contributors frequently map complex buildings (such as Adelaide University Village, OSM Way #253720976) as simple 4-corner bounding boxes, completely omitting interior courtyards. 

This causes two major issues:
1. **2D Geometry Flaw**: The building polygon is ingested as a solid rectangle without inner ring holes (`holes=[]`).
2. **Elevation Gap**: Because no DSM is supplied, `dsm_void_detector.py` does not run, and the panel optimizer tiles solar modules across open air.

### The Hybrid Solution (Option 3):
- **Layer 1 (2D Precision Boundaries)**: Ingest **Microsoft Global ML Building Footprints** (via Overture Maps GeoParquet / Bing API), which uses neural network semantic segmentation to extract true roof boundaries with interior courtyard holes.
- **Layer 2 (3D LiDAR Digital Twin)**: For Australian addresses, automatically query the free **ELVIS (Elevation Foundation Spatial Data) 1m LiDAR DSM** service. This feeds real 3D laser elevation directly into our existing `dsm_void_detector.py`, `roof_planes.py`, and `shadow_sim.py` without requiring manual file uploads.
- **Layer 3 (CAD Control)**: Add an interactive "Keep-Out / Exclusion Zone" drawing tool in `solar-web` so users can draw custom keep-out boxes over rooftop HVAC, skylights, or unmapped terraces.

---

## 2. Technical Architecture & Data Flow

```
[User Request: Address or Lat/Lon]
                 │
                 ▼
  ┌────────────────────────────────────────┐
  │  Geocoding & Location Resolution       │
  │  (Nominatim / LocalMetricFrame)        │
  └──────────────────┬─────────────────────┘
                     │
         ┌───────────┴───────────┐
         ▼                       ▼
┌──────────────────┐    ┌──────────────────────────────────┐
│ Microsoft ML     │    │ Australia ELVIS LiDAR Auto-Fetch │
│ Building Provider│    │ (Geoscience Australia WCS 1m)    │
│                  │    │                                  │
│ Ingests 2D poly  │    │ Pulls 1m DSM raster slice;       │
│ with inner holes │    │ Triggers dsm_void_detector.py    │
└────────┬─────────┘    └────────────────┬─────────────────┘
         │                               │
         └───────────────┬───────────────┘
                         ▼
        ┌──────────────────────────────────┐
        │ Usable Area & Setback Processor  │
        │ - Carves out courtyard void      │
        │ - Applies 0.5m setback to shell  │
        │ - Dilates inner courtyard hole   │
        └────────────────┬─────────────────┘
                         ▼
        ┌──────────────────────────────────┐
        │ Panel CAD Optimizer              │
        │ 0 panels placed in courtyard     │
        └────────────────┬─────────────────┘
                         ▼
        ┌──────────────────────────────────┐
        │ 2D GeoJSON & 3D .glb Output      │
        │ Visualized in MapLibre & Three.js│
        └──────────────────────────────────┘
```

---

## 3. Phased Implementation Roadmap

### Phase 1: Microsoft ML Footprints Provider (`solar-api`)
- Create `solar-api/app/providers/ml_footprint_provider.py`.
- Query high-resolution satellite-derived building polygons (via Overture Maps / Microsoft Building Footprints GeoParquet / API).
- Extract both exterior shells and interior hole rings:
  ```python
  Polygon(shell=local_shell, holes=local_holes)
  ```
- Hook into `fetch_osm_buildings` in `osm_provider.py` as the primary priority before falling back to Overpass.

### Phase 2: Automated Australian Government LiDAR Ingestion (`solar-api`)
- Create `solar-api/app/providers/elvis_lidar_provider.py`.
- Check if coordinates are within Australia bounding bounds (`lat: [-44.0, -10.0]`, `lon: [112.0, 154.0]`).
- If no `dsm_id` was manually uploaded, automatically query Geoscience Australia's ELVIS open 1m elevation service for a $120\text{m} \times 120\text{m}$ bounding box around `(lat, lon)`.
- Cache and wrap the raster into `LocalElevationGrid`.
- Automatically upgrade analysis from `osm_fallback` to `high_precision_dsm` mode.

### Phase 3: Setback & Geometric Void Filtering Validation
- Verify that `poly.buffer(-setback_m)` properly contracts outer shells while expanding interior holes.
- In `dsm_void_detector.py`, ensure detected negative elevation anomalies merge cleanly with vector holes using Shapely `unary_union`.
- In `panel_optimizer.py`, verify that `usable_geom.contains(panel_poly)` rejects any candidate panel intersecting the courtyard or its setback.

### Phase 4: Frontend Interactive Keep-Out Tool (`solar-web`)
- In `solar-web/src/components/Map2DViewer.tsx`, add an interactive "Draw Keep-Out" polygon tool.
- Pass optional `exclusion_polygons` in `AnalyzeRequest` / `QuoteRequest`.
- In `usable_area.py`, subtract any user exclusions:
  ```python
  usable_geom = usable_geom.difference(unary_union(user_exclusions))
  ```

### Phase 5: End-to-End Testing & Verification
- Unit test in `tests/test_ml_footprints.py` verifying parsing of donut-shaped buildings with courtyards.
- Integration test for Adelaide University Village (`-34.92878, 138.59113`), verifying:
  - Central courtyard is detected and empty.
  - Total panel count excludes the void.
  - GeoJSON and 3D glTF mesh render the hollow atrium.
- Run frontend test suite (`npm test`) and backend pytest suite.

---

## 4. Acceptance Criteria
1. Buildings with internal courtyards (such as Adelaide University Village) retain the central hole in their 2D footprint.
2. Zero solar panels are placed in the central void or within its safety setback.
3. Australian sites automatically pull 1m LiDAR elevation when available, unlocking `high_precision_dsm` mode without manual file uploads.
4. MapLibre 2D viewer and Three.js 3D viewer render the building with an open central courtyard.
5. All test suites pass cleanly with 0 regressions.
