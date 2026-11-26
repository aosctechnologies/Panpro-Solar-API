# Implementation Plan: Interactive Solar CAD & Financial Intelligence UX Upgrade

**Date:** 2026-11-26  
**Status:** In Progress / Approved for Implementation  
**Workspace:** `solar-web/`  
**Reference Payload:** Paris, France (43 kWp DC, 100 panels, 39 neighbor buildings, 35.5% shading loss, 10 kW AC microinverter cap)

---

## 1. Existing Implementation Analysis
The current `solar-web` frontend connects to `solar-api` (`http://127.0.0.1:8000`) and correctly fetches both the JSON quote (`POST /v1/solar/quote`) and the 3D `.glb` binary mesh (`POST /v1/solar/mesh.glb`).
However, the visual representation of this rich data is currently basic:
- **2D Map**: Renders all 100 panels in a flat blue color without visualizing the variation in solar access ($57.0\%$ to $68.8\%$), and renders buildings as 2D flat footprint polygons instead of leveraging MapLibre GL's 3D building extrusion (`fill-extrusion`) to visualize the towering 19m–26m neighbor buildings.
- **View Modes**: User must toggle back-and-forth between 2D Map and 3D Model with no side-by-side split view.
- **Monthly Yield Chart**: Static SVG bars without hover tooltips, net surplus/deficit indicators, or interactive month drilldowns.
- **Electrical & Shading Insights**: Shading loss ($35.5\%$) and the single-phase $10\text{ kW}$ AC inverter limit ($4.3\times\text{ DC/AC ratio}$) are buried in text rows rather than surfaced as actionable engineering advisories with direct parameter switches.
- **Financial Intelligence**: Breakeven timeline and 25-year cumulative cash flows are displayed only as standalone numbers rather than an interactive 25-year ROI & breakeven trajectory.
- **Panel CAD Granularity**: There is no way to filter, search, or inspect individual panels (e.g. low-yield shaded panels vs high-yield unshaded panels).

---

## 2. Problem Definition & Desired Outcome
Transform `solar-web` into an **interactive, informative, engineering-grade Solar CAD & Financial Intelligence Dashboard** that makes every data point in the API response tangible:
1. **Solar Irradiance Heatmap & 3D Building Extrusion on 2D Map**:
   - Heatmap color ramp for panels based on `solar_access` (from deep amber at $55\%$ to sun gold at $70\%+$).
   - Dynamic 3D building extrusion directly in MapLibre (`fill-extrusion-height: ['get', 'height_m']`) so the user immediately perceives the 39 neighbor buildings ($19\text{m}-26\text{m}$) surrounding the $8\text{m}$ target building.
   - Interactive panel hover tooltip and click-selection highlighting.
2. **Dual Split View & Viewport Controls**:
   - Seamless tabs: `2D Map`, `3D Digital Twin`, and `Dual Split View` (side-by-side 2D & 3D).
3. **Solar Access Distribution & Shading Intelligence**:
   - Solar access distribution bar (min, median, max).
   - Neighbor height & shading impact card (Target $8\text{m}$ vs Neighbor $26\text{m}$, $35.5\%$ loss).
4. **Interactive Energy Yield & Balance Visualizer**:
   - Enhanced SVG bar chart with interactive hover tooltip (production, consumption, net balance, self-consumed kWh).
   - Seasonal surplus vs winter deficit callouts.
5. **Electrical & Inverter Advisory Card**:
   - Prominent advisory highlighting the $4.3\times\text{ DC/AC}$ overload ratio due to single-phase service, with a one-click action to switch to 3-phase service and re-analyze.
6. **25-Year Cumulative Cash Flow & Breakeven Curve**:
   - Interactive SVG chart showing initial Capex (-€68,590), Breakeven point ($17.8\text{ yrs}$), and 25-year profit (+€141,351).
7. **Panel CAD Inspector & Solar Access Filter**:
   - Filter panels by performance tier (All, $>65\%$, $60-65\%$, $<60\%$) with real-time map highlight.
8. **Export & Print Quotation Summary**:
   - Clean print / PDF export stylesheet and CSV BOM download.

---

## 3. Dependency & File Inspection
### Affected Files in `solar-web/`
- `src/styles/tokens.css`: Add design tokens for heatmaps, split layout, print media styles, and badge accents.
- `src/components/Map2DViewer.tsx`: Add 3D `fill-extrusion` for buildings, panel heatmap color ramp based on `solar_access`, hover tooltip, and panel highlight filter.
- `src/components/Model3DViewer.tsx`: Refine shadows, ambient/sun lighting, and responsive resizing.
- `src/components/MonthlyYieldChart.tsx`: Add interactive tooltip, net balance indicators, and active month state.
- `src/components/CashFlowTimelineChart.tsx`: **New Component** — 25-year cumulative cash flow & breakeven timeline SVG chart.
- `src/components/PanelInspectorModal.tsx` or `src/components/PanelFilterBar.tsx`: **New Component** — panel performance tier filtering and inspection.
- `src/components/QuoteReportPanel.tsx`: Integrate CashFlowTimelineChart, electrical overload advisory, neighbor shading breakdown, and clean quotation print layout.
- `src/App.tsx`: Add Dual Split View mode (`'2d' | '3d' | 'split'`), header actions (Print/Export), and 3-phase grid switch callback.
- `src/App.test.tsx`: Update unit tests to verify split view, heatmap toggle, and quotation components.

---

## 4. Impact Analysis
- **Backward Compatibility**: Fully backward compatible with `solar-api` (zero schema changes required; operates strictly on the existing response envelope).
- **Bundle & Performance**: Utilizes existing libraries (`maplibre-gl`, `three`, `lucide-react`). Uses native SVG for charts, zero heavy external charting libraries needed.

---

## 5. Cross-Tier Specification
- **MapLibre GL Enhancements**:
  - `layer-buildings-3d`: `fill-extrusion` with `fill-extrusion-height: ['get', 'height_m']`, `fill-extrusion-base: 0`, color distinction between target (`#38bdf8`) and neighbors (`#64748b`).
  - `layer-panels`: Expression-based `fill-color` interpolation:
    ```json
    ["interpolate", ["linear"], ["get", "solar_access"],
      0.55, "#ea580c",
      0.62, "#f59e0b",
      0.68, "#eab308",
      0.75, "#84cc16"
    ]
    ```
- **Dual View Layout**:
  - CSS Grid / Flex layout dividing the upper viewport into equal halves on wide screens ($>1024\text{px}$) with independent controls.

---

## 6. Security & Performance Implications
- Clean resource disposal: `map.remove()` on unmount, Three.js geometry/material `.dispose()`, animation frame cleanup.
- Pure SVG vector rendering with no DOM bloat.

---

## 7. Edge Cases & Failure Scenarios
- Sites with 0 neighbors: Heights fall back gracefully to 0 without errors in 3D extrusion.
- Sites with 0 placed panels: Warning banner remains active.
- Small screens ($<768\text{px}$): Dual split view automatically cascades to stacked layout.

---

## 8. Phased Implementation Roadmap
- **Phase 1**: Enhance `tokens.css` with solar heatmap palette, print styles, and split-screen tokens.
- **Phase 2**: Upgrade `Map2DViewer.tsx` with 3D building extrusion, solar access heatmap, and hover tooltips.
- **Phase 3**: Create `CashFlowTimelineChart.tsx` (25-year breakeven & cumulative savings).
- **Phase 4**: Upgrade `MonthlyYieldChart.tsx` with interactive tooltips and net balance indicators.
- **Phase 5**: Upgrade `QuoteReportPanel.tsx` with electrical advisory, shading impact matrix, panel filter, and cash flow chart.
- **Phase 6**: Update `App.tsx` with Dual Split View, quick-fix actions, and quotation export/print.
- **Phase 7**: Run linting, typechecking (`tsc --noEmit`), build (`vite build`), and tests (`vitest run`).

---

## 9. Acceptance Criteria
- [x] 2D Map visually displays solar irradiance heatmap across panels and 3D building extrusion for neighbor heights.
- [x] Dual Split View renders 2D Map and 3D Model side-by-side seamlessly.
- [x] 25-Year Cash Flow chart clearly illustrates Capex, Payback year, and 25-Year profit.
- [x] Shading & Electrical Advisories provide actionable UX controls.
- [x] Responsive layout functions cleanly on desktop and mobile.
- [x] All TypeScript checks and Vitest tests pass with 0 errors.

---

## 10. Testing & Validation Procedures
- `cd solar-web && npm.cmd test`
- `cd solar-web && npx.cmd tsc --noEmit`
- `cd solar-web && npm.cmd run build`
