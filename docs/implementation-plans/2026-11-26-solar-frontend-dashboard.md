# Implementation Plan: Solar Panel Management Frontend (`solar-web`)

**Date:** 2026-11-26  
**Status:** Pending Approval  
**Target Workspace:** `c:\Users\DELL\Desktop\Solar APi\solar-web`  
**Backend API:** `http://127.0.0.1:8000` (`solar-api`)

---

## 1. Existing Implementation Analysis
- `solar-api` (FastAPI) is live at `http://127.0.0.1:8000` with:
  - `POST /v1/solar/upload-dsm` (optional GeoTIFF DSM/DTM upload -> `raster_id`)
  - `POST /v1/solar/quote` (accepts `address` or `lat`/`lon` + consumption, tariff, roof, battery, and financial inputs; returns `location`, `building_heights`, `roof_facets`, `placement`, `energy_yield`, `system_bom`, `financials`, `assumptions_used`, and WGS84 `geojson` layers: `buildings`, `trees`, `roof_facets`, `usable_area`, `panels`)
  - `POST /v1/solar/mesh.glb` (returns binary glTF `.glb` 3D scene of target building, neighbors, trees, and placed panels)
- Currently there is no frontend UI; users can only inspect raw JSON via Swagger UI (`/docs`).

---

## 2. Problem Definition & Desired Outcome
Build a production-grade **React + TypeScript + Vite** web application (`solar-web/`) for a **Solar Panel Management System** where an engineer or sales estimator can:
1. Enter a **home address** (or **latitude/longitude**) plus optional **DSM GeoTIFF** and **quotation parameters** (monthly usage, tariff, currency, roof material, grid phase, battery, incentives).
2. View the **2D interactive map** with all GeoJSON layers (target & neighbor buildings, trees, roof facets, usable area, placed solar panels) and inspect individual facets/panels.
3. Switch seamlessly to (or view side-by-side) the **3D reconstructed model (`.glb`)** with orbit/zoom/pan controls.
4. Review the complete **Engineering & Financial Quotation**: KPI summary, monthly production vs. consumption chart, roof facets table, BOM specification, 25-year financial breakdown, and missing-input assumptions checklist.

---

## 3. Dependency & File Inspection
### Frontend Stack (`solar-web/package.json`)
- **Framework**: `react`, `react-dom`, `vite`, `typescript`
- **2D Map**: `maplibre-gl` (WebGL-accelerated 2D/tilted vector & GeoJSON map; zero API key required using OpenFreeMap style/OSM raster fallback)
- **3D Viewer**: `three`, `@types/three` (`GLTFLoader` + `OrbitControls` for `.glb` rendering)
- **Icons**: `lucide-react`
- **Testing & Linting**: `vitest`, `@testing-library/react`, `eslint`

### Proposed Folder Structure
```text
solar-web/
├── .env.example
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
└── src/
    ├── main.tsx
    ├── App.tsx                     # Layout shell, state orchestration, 4 UI states
    ├── styles/
    │   └── tokens.css              # Design tokens (colors, spacing, tabular-nums, a11y focus)
    ├── api/
    │   └── solarClient.ts          # Typed fetch wrappers for /quote, /mesh.glb, /upload-dsm
    ├── types/
    │   └── solar.ts                # Strict TypeScript interfaces mirroring solar-api schemas
    └── components/
        ├── SiteInputPanel.tsx      # Address / Lat-Lon, DSM upload, tariff/roof/battery form
        ├── Map2DViewer.tsx         # MapLibre GL GeoJSON viewer + layer toggles + popup
        ├── Model3DViewer.tsx       # Three.js .glb loader + OrbitControls + camera reset
        ├── MonthlyYieldChart.tsx   # Responsive SVG bar chart (Jan-Dec prod vs consumption)
        └── QuoteReportPanel.tsx    # KPIs, Roof Facets table, BOM, Financials, Assumptions
```

---

## 4. Impact Analysis
- **Zero Backend Breaking Changes**: `solar-api` already has `CORSMiddleware(allow_origins=["*"])` and all required endpoints (`/v1/solar/quote`, `/v1/solar/mesh.glb`, `/v1/solar/upload-dsm`).
- **Isolation**: `solar-web/` lives cleanly alongside `solar-api/` and `Helios/`.

---

## 5. Cross-Tier Specification
- **Data Fetching**:
  - Submitting the form fires `POST /v1/solar/quote` and `POST /v1/solar/mesh.glb` in parallel (`Promise.allSettled`) so the 2D GeoJSON layers, quotation metrics, and 3D `.glb` binary blob are ready together.
  - GeoTIFF upload fires `POST /v1/solar/upload-dsm` immediately on file selection and populates `dsm_id`.
- **4 Mandatory UI States**:
  1. *Empty State*: Clean onboarding prompt with example addresses (Paris, Belconnen, Amritsar) to test in one click.
  2. *Loading State*: Skeleton placeholders for KPIs, map/3D viewport, and quote cards without layout shift.
  3. *Error State*: Clear diagnostic message from `ApiResponse.error` (e.g. `GEOCODING_FAILED`, `INVALID_RASTER`) with a Retry action.
  4. *Success State*: Interactive 2D/3D viewport + full estimation & quotation dashboard.

---

## 6. Security & Performance Implications
- **API URL Config**: Externalized via `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`).
- **Memory Management**: Revoke `URL.createObjectURL` / dispose Three.js geometries, materials, and `WebGLRenderer` on unmount or re-fetch to prevent GPU memory leaks.
- **Input Validation**: Client-side bounds on `lat`/`lon`, numeric inputs, and `.tif`/`.tiff` file extension check before upload.

---

## 7. Edge Cases & Failure Scenarios
- **0 placed panels** (e.g., heavy urban shading): Show `0` panels gracefully with a diagnostic banner explaining `mean_solar_access` vs `min_solar_access` and allow lowering the shading threshold slider.
- **3D `.glb` load failure or WebGL unavailable**: Show a clean fallback message in the 3D tab while keeping the 2D Map and Quote Report fully functional.
- **Long geocoding / upstream delay**: AbortController cancellation if the user submits a new search while an older request is in flight.

---

## 8. Phased Implementation Roadmap
- **Phase 1 — Scaffold, Design Tokens & Typed API Client**: Initialize `solar-web/` with Vite + React + TypeScript, `tokens.css`, `src/types/solar.ts`, and `src/api/solarClient.ts`.
- **Phase 2 — Site Input & Quotation Form (`SiteInputPanel.tsx`)**: Address / Lat-Lon mode switch, quick-fill sample addresses, GeoTIFF DSM upload, and collapsible quotation/engineering parameters (consumption, tariffs, currency, roof material, phase, battery, incentives, `min_solar_access`).
- **Phase 3 — 2D Map & 3D `.glb` Model Viewers (`Map2DViewer.tsx`, `Model3DViewer.tsx`)**:
  - 2D MapLibre GL map rendering `buildings`, `trees`, `roof_facets`, `usable_area`, and `panels` GeoJSON layers with color-coding, layer visibility toggles, and click-to-inspect properties.
  - 3D Three.js viewer loading the binary `.glb` stream with `OrbitControls`, directional sun lighting, grid helper, and camera reset.
- **Phase 4 — Estimation & Quotation Dashboard (`MonthlyYieldChart.tsx`, `QuoteReportPanel.tsx`, `App.tsx`)**: KPI summary strip (`tabular-nums`), Jan–Dec production vs. consumption chart, roof facets table, BOM specification, 25-year financial summary, and `assumptions_used` checklist.
- **Phase 5 — Verification & End-to-End Check**: Run `tsc --noEmit`, `npm run build`, `vitest`, and start the dev server to verify live integration against `solar-api`.

---

## 9. Acceptance Criteria
- [ ] User can enter a street address (or lat/lon) and receive full quote + 2D GeoJSON + 3D `.glb` output.
- [ ] 2D tab renders all 5 GeoJSON layers with working toggles and auto-fits bounds to the site.
- [ ] 3D tab renders the `.glb` building, neighbors, trees, and solar panels with smooth orbit/zoom.
- [ ] Loading, Empty, Error, and Success states are all handled cleanly.
- [ ] `tsc --noEmit`, `npm run build`, and `vitest` pass with zero errors.

---

## 10. Testing & Validation Procedures
- `npm run typecheck` (`tsc --noEmit`)
- `npm run build` (`vite build`)
- `npm test` (`vitest run` — API client + component state tests)
