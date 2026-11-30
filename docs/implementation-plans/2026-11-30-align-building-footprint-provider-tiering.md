# Implementation Plan: Prioritize Satellite-Aligned ML Footprints Over Stale Cadastral Boundaries

**Date**: 2026-11-30  
**Feature Name**: `align-building-footprint-provider-tiering`  
**Target Scope**: 
- `solar-api/app/providers/osm_provider.py`
- `solar-api/tests/test_au_buildings.py`

---

## 1. Existing Implementation Analysis
In `solar-api/app/providers/osm_provider.py`:
- `fetch_osm_buildings` currently checks:
  1. `fetch_au_buildings`: ACT Government & WA State Cadastral FeatureServers.
  2. `fetch_ml_buildings`: Universal Microsoft Global ML + Overture Maps building footprints.
  3. `fetch_openfreemap_buildings`: OpenFreeMap vector tiles.
  4. Overpass API: OpenStreetMap raw API.

### The Problem
- State cadastral building layers (specifically ACT Government `ACTGOV_BUILDING_FOOTPRINTS`) represent historical planning/surveyor wall boundaries from the 1970s.
- For `23 Kinkead Street, Evatt` (`Block 1, Section 29`), the government's polygon (`act-bldg-126275`) has a **historical registration shift of ~6.5 meters** into the backyard grass.
- Furthermore, the ACT Government database has no footprints at all for neighboring houses (#17, #19, #21), causing them to fall through to Microsoft Global ML.
- Consequently, neighboring houses receive **accurate, modern AI satellite roof outlines**, while House #23 is trapped in an outdated, shifted government survey polygon that does not align with the satellite aerial photography base layer.

---

## 2. Proposed Architectural Solution
1. **Tier 1: Universal Microsoft Global ML + Overture Satellite Footprints**:
   - Because the 2D viewer base map uses high-resolution satellite imagery (Esri World Imagery / ACTmapi 75mm Aerial), building outlines must match what the user actually sees on screen.
   - Microsoft Global ML footprints are derived via computer vision segmentation directly from modern orthorectified aerial imagery, ensuring 100% spatial alignment with the satellite basemap across every house on the street.
2. **Tier 2: Authoritative State Cadastres (ACT / WA)**:
   - Used as high-fidelity fallback when ML vector tiles are missing or unpopulated in remote/rural areas.
3. **Preserve Cadastral Address & Parcel Metadata**:
   - The address and planning identity (`Block 1, Section 29, Evatt`) remains fully preserved via the Australian Address Provider (`australian_address_provider.py`), while the geometry comes from the true satellite-aligned rooftop footprint.

---

## 3. Phased Implementation Roadmap

### Phase 1: Reorder Footprint Tiers in `osm_provider.py`
- In `fetch_osm_buildings`, promote `fetch_ml_buildings` to Tier 1.
- Fall back to `fetch_au_buildings` (State Cadastres) if `fetch_ml_buildings` returns `placeholder-target`.
- Fall back to `fetch_openfreemap_buildings` then Overpass if cadastral data is also unavailable.

### Phase 2: Automated Testing & Verification
- Add a dedicated test in `solar-api/tests/test_au_buildings.py` verifying:
  - `fetch_osm_buildings` returns the satellite-aligned ML footprint for Kinkead Street.
  - Geometry bounds match the modern satellite rooftop rather than the shifted 6.5m backyard polygon.
- Run `pytest solar-api/tests` to verify all 26+ tests pass.

### Phase 3: Visual Verification
- Re-run analysis for `23 Kinkead Street, Evatt` and verify the rooftop facet sits squarely over the house on the satellite map without spilling into the backyard.

---

## 4. Acceptance Criteria
1. The roof footprint for `23 Kinkead Street, Evatt` aligns with the visible house on the satellite map.
2. The entire street displays consistent, satellite-aligned building geometries.
3. All Pytest backend tests pass cleanly.
