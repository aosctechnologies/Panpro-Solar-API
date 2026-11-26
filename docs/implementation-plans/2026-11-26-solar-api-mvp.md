# Implementation Plan: Solar Analysis & Panel Placement API (`solar-api`)

**Date:** 2026-11-26  
**Status:** Pending Approval  
**Target Workspace:** `c:\Users\DELL\Desktop\Solar APi\solar-api`

---

## 1. Existing Implementation Analysis
- The workspace currently contains the cloned reference repository [`Helios`](file:///c:/Users/DELL/Desktop/Solar%20APi/Helios), a client-side Home Assistant Lovelace card (TypeScript + Lit).
- Reusable algorithms from `Helios` to port to Python:
  - `src/core/time/sun.ts`: Solar altitude/azimuth (`getSunPosition`) and Haurwitz + Kasten-Czeplak irradiance (`computeIrradianceWm2`).
  - `src/data/sources/horizon.ts`: Radial terrain horizon sampling against Open-Meteo elevation API (`HorizonProfile`).
  - `src/data/weather.ts`: Multi-model Open-Meteo weather fetching and effective cloud cover (`low + 0.6*mid + 0.2*high`).
- `Helios` will remain untouched as a reference; the new Python + FastAPI service will live in a clean sibling directory `solar-api/`.

---

## 2. Problem Definition & Desired Outcome
Build a production-grade **Python + FastAPI** microservice for a Solar Panel Management System that accepts a site location (`lat`, `lon`, optional building polygon, optional uploaded DSM/DTM GeoTIFF) and computes:
1. **Building height detection** (target & neighbors).
2. **Surrounding building & tree height analysis** (from nDSM + building footprint masks).
3. **3D building reconstruction** (JSON/GeoJSON + on-demand `.glb` glTF export).
4. **Roof slope & orientation detection** (RANSAC plane segmentation into roof facets with `tilt_deg`, `azimuth_deg`, `area_m2`).
5. **Shadow simulation** (hourly annual ray-casting / horizon-masking against neighbor buildings, trees, and far-field terrain).
6. **Usable rooftop area calculation** (fire setbacks, obstruction/roughness filtering, minimum solar-access threshold).
7. **Optimized solar panel placement** (portrait/landscape grid packing with inter-row spacing and annual kWh yield ranking via `pvlib`).

---

## 3. Dependency & File Inspection
### New Project Stack (`solar-api/pyproject.toml`)
- **Web & Validation**: `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-multipart` (GeoTIFF upload)
- **Geospatial & Raster**: `rasterio`, `shapely`, `pyproj`, `numpy`, `scipy`
- **3D & Solar Physics**: `trimesh` (3D mesh + `.glb` export), `pvlib` (POA irradiance & PV yield)
- **HTTP & Testing**: `httpx` (async Open-Meteo / Overpass / OpenTopography clients), `pytest`, `pytest-asyncio`, `ruff`, `mypy`

---

## 4. Impact Analysis
- **Isolation**: `solar-api/` is a standalone Python project; zero modifications to `Helios/`.
- **Data Modes**:
  - **High-Precision Mode (DSM/DTM GeoTIFF)**: Full roof plane segmentation, tree height analysis, obstruction detection, and 3D roof reconstruction.
  - **Public / Fallback Mode (OSM + Open-Meteo)**: Fetches OSM building footprints (Overpass API) and terrain elevation (Open-Meteo), using OSM `height`/`building:levels` and flat-roof assumptions when no LiDAR/DSM is available for a coordinate.

---

## 5. Cross-Tier Specification
- **API Envelope**: Standard `{ "success": true, "data": ..., "error": null, "meta": ... }` JSON responses with GeoJSON `FeatureCollection` payloads for map layers.
- **Endpoints (`app/api/routes.py`)**:
  - `GET /health` — Readiness & dependency check.
  - `POST /v1/solar/analyze` — Full pipeline (JSON + GeoJSON: heights, 3D building summary, roof facets, shadow heatmap summary, usable area, optimal panel layout, annual kWh).
  - `POST /v1/solar/upload-dsm` — Upload/register local DSM (and optional DTM) GeoTIFFs with magic-byte/MIME validation and size limits.
  - `POST /v1/solar/mesh.glb` — On-demand binary glTF (`.glb`) 3D reconstruction of target building, surrounding buildings/trees, and placed panels.
- **Configuration**: Externalized via `.env` and `.env.example` (API timeouts, max upload size, default panel dimensions/wattage, setback meters, public provider URLs).

---

## 6. Security & Performance Implications
- **Upload Security**: Validate GeoTIFF magic bytes (`II*\x00` / `MM\x00*` / BigTIFF), enforce strict max file size (e.g., 100 MB), randomize stored filenames, and prevent path traversal.
- **SSRF Protection**: Allowlist outbound provider base URLs (`api.open-meteo.com`, `overpass-api.de`, `portal.opentopography.org`) and validate/bound `lat`/`lon` inputs (`[-90, 90]`, `[-180, 180]`).
- **Performance**: Vectorize shadow ray-casting and plane fitting with `numpy`; cap grid resolution (e.g., `0.5m` default) and hourly simulation steps (e.g., representative solar days or 8760 vectorized matrix) to keep response times bounded.

---

## 7. Edge Cases & Failure Scenarios
- **No DSM available for location**: Gracefully degrade to OSM + Open-Meteo fallback and clearly flag `data_quality: "osm_fallback"` in `meta`.
- **CRS mismatch**: Reproject GeoTIFFs and OSM polygons dynamically to local UTM (`pyproj`) for metric calculations, then transform outputs back to WGS84 (`EPSG:4326`) for GeoJSON.
- **Upstream rate limits / timeouts**: Async `httpx` timeouts + structured `502`/`504` error envelopes without leaking internal stack traces.
- **No usable roof area**: Return `200 OK` with `usable_area_m2: 0`, `panels: []`, and diagnostic reasons (e.g., heavy shading or area below minimum panel size).

---

## 8. Phased Implementation Roadmap
- **Phase 1 — Project Scaffold & Core Math**: `pyproject.toml`, `.env.example`, FastAPI app, Pydantic schemas, `solar_math.py` (ported from `Helios` + `pvlib`).
- **Phase 2 — Providers**: `osm_provider.py` (footprints), `weather_provider.py` (Open-Meteo weather + horizon), `dsm_provider.py` (local GeoTIFF + public DSM fetcher with CRS reprojection).
- **Phase 3 — 3D Reconstruction & Heights**: `height_analysis.py` (building & tree nDSM extraction), `roof_planes.py` (RANSAC plane detection for slope/azimuth + `trimesh` `.glb` builder).
- **Phase 4 — Shadow Simulation & Panel Optimizer**: `shadow_sim.py` (annual solar access grid), `usable_area.py` (setbacks & filtering), `panel_optimizer.py` (2D packing + kWh ranking).
- **Phase 5 — API Routes, Tests & Verification**: Wire `/v1/solar/*` endpoints, synthetic DSM/OSM unit & integration tests, `ruff`, `mypy`, `pytest`.

---

## 9. Acceptance Criteria
- [ ] `POST /v1/solar/analyze` returns valid JSON + GeoJSON in both DSM GeoTIFF mode and OSM fallback mode.
- [ ] Roof slope (`tilt_deg`) and orientation (`azimuth_deg`) are accurately recovered on synthetic pitched/flat DSM test fixtures.
- [ ] Surrounding buildings and tree clusters are separated and reduce simulated solar access on shaded roof cells.
- [ ] Usable area respects configured edge setbacks and excludes shaded/steep regions.
- [ ] Placed panels fit strictly inside usable facet polygons without overlap and report annual kWh.
- [ ] `POST /v1/solar/mesh.glb` returns a valid binary glTF file.
- [ ] All unit/integration tests (`pytest`), type checks (`mypy`), and lint checks (`ruff`) pass.

---

## 10. Testing & Validation Procedures
- `pytest` — Unit tests for solar math, RANSAC roof plane detection, shadow simulation, usable area, panel packing, and FastAPI endpoint integration tests (using synthetic GeoTIFFs and mocked external HTTP calls).
- `ruff check app tests` — Linting and formatting check.
- `mypy app` — Strict static type checking.
