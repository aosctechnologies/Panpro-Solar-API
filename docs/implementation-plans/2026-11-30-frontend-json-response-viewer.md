# Implementation Plan: Frontend Building JSON Response Viewer

**Date**: 2026-11-30  
**Feature Name**: `frontend-json-response-viewer`  
**Target Scope**: 
- `solar-web/src/components/JsonResponseViewer.tsx` (new component)
- `solar-web/src/components/JsonResponseViewer.test.tsx` (new test file)
- `solar-web/src/App.tsx` (view mode integration)

---

## 1. Existing Implementation Analysis
Currently, when a user analyzes a site via `SiteInputPanel`, `App.tsx` fetches the complete `QuoteResponseData` from `/v1/solar/analyze-and-quote`.
This payload contains:
- `location`: coordinates, address, and building name.
- `building_heights`: target roof/eaves/peak heights, neighbor count, tree count.
- `roof_facets`: individual facet azimuth, tilt, usable area, and solar access.
- `placement`: total panels, capacity, and estimated generation.
- `energy_yield`: consumption, offset %, and monthly generation breakdown.
- `system_bom`: inverters, panel specs, and racking type.
- `financials`: CAPEX, payback years, LCOE, and 25-year ROI.
- `geojson`: raw vector feature collections for buildings, trees, facets, and panels.

The viewport currently offers three segmented view modes:
- `2d`: Map2DViewer
- `3d`: Model3DViewer
- `split`: Dual Split (side-by-side 2D & 3D)

There is currently no way for a user, engineer, or API integrator to inspect or export the raw structured building JSON response on the frontend.

---

## 2. Problem Definition & Desired Outcome
- **Requirement**: Allow the user to view the building's complete JSON response on the frontend in a clean, professional, and readable format once the address is analyzed and the map is loaded.
- **Desired User Experience**:
  - A new segmented control option: `{ } JSON Data` (with code icon) alongside `2D Heatmap`, `3D Model`, and `Dual Split`.
  - An interactive, syntax-highlighted code viewer styled with the Korean Minimal warm palette.
  - Quick-filter pills to view either the full JSON or isolate specific sections (`Building Heights`, `Roof Facets`, `Placement`, `Energy Yield`, `Financials`, `GeoJSON`).
  - Action buttons: **Copy to Clipboard** (with visual confirmation) and **Download .json** (with clean filename).
  - High performance: instantaneous rendering of client-side in-memory data with zero additional network requests.

---

## 3. Component Architecture & Design

### Component: `solar-web/src/components/JsonResponseViewer.tsx`
- **Props**: `data: QuoteResponseData`
- **Sub-features**:
  1. **Toolbar Header**:
     - Metric chip displaying payload size (e.g. `24.8 KB`) and top-level key count.
     - Section filter pills (`All`, `Building Heights`, `Roof Facets`, `Placement`, `Energy Yield`, `Financials`, `GeoJSON`).
     - Action buttons:
       - `Copy JSON`: writes formatted JSON string to `navigator.clipboard`.
       - `Download .json`: creates a temporary download link from `Blob` (`application/json`).
  2. **Syntax Highlighted Code Box**:
     - Pre-formatted text with token styling:
       - Keys: `var(--color-slate-blue)`
       - Strings: `var(--color-warm-amber, #b45309)`
       - Numbers: `var(--color-olive, #2d5a27)`
       - Booleans / Null: `var(--accent-purple, #6b21a8)`
     - Line numbers gutter for high-density readability.
     - Max height `480px` with vertical and horizontal scrolling.

---

## 4. Phased Implementation Roadmap

### Phase 1: Create `JsonResponseViewer.tsx`
- Implement modular, standalone component in `solar-web/src/components/JsonResponseViewer.tsx`.
- Include syntax highlighter function, section filtering, copy to clipboard with toast/status feedback, and file download handler.
- Adhere strictly to the "No Code Cramming" rule (< 280 lines).

### Phase 2: Integrate into `App.tsx`
- Extend `viewMode` state type: `'2d' | '3d' | 'split' | 'json'`.
- Import `Code2` or `FileCode` icon from `lucide-react`.
- Add the `JSON Data` tab to the segmented control.
- Render `<JsonResponseViewer data={quoteData} />` inside the main viewport card when `viewMode === 'json'`.

### Phase 3: Unit Testing & Build Verification
- Write comprehensive tests in `solar-web/src/components/JsonResponseViewer.test.tsx` verifying:
  - Renders formatted JSON text.
  - Filters to specific sections when filter pills are clicked.
  - Copies JSON to clipboard on click.
  - Generates download blob URL.
- Run `npm test -- --run` to ensure all Vitest tests pass.
- Run `npx tsc --noEmit` to ensure 0 TypeScript compilation errors.
- Run `npm run build` to verify production bundle build.

---

## 5. Acceptance Criteria
1. The segmented control in the viewport header displays `{ } JSON Data`.
2. Clicking `{ } JSON Data` displays the complete, formatted, syntax-highlighted building JSON.
3. Filter pills allow instant switching between the full payload and isolated subsets (`building_heights`, `roof_facets`, `geojson`, etc.).
4. Clicking "Copy JSON" copies the active JSON to the user's clipboard.
5. Clicking "Download .json" triggers an immediate file download.
6. TypeScript passes with 0 errors.
7. All frontend unit and integration tests pass.
