# Implementation Plan: Korean Minimal UI Redesign for Panpro Solar API

**Date:** 2026-11-26  
**Status:** Pending User Approval  
**Workspace:** `solar-web/`  
**Target Design Language:** Korean Minimal (Warm white `#faf9f7`, Slate blue `#3d4a5c`, low-saturation pastels, generous radii 16–24px, 1px hairline borders at 10% opacity, Pretendard typography, zero uppercase, zero wide tracking).

---

## 1. Existing Implementation Analysis
- Currently, `solar-web` uses an Apple-inspired design system (`#f5f5f7` cool-grey background, `#1d1d1f` near-black text, `#0071e3` high-saturation electric blue accents, 14–18px radii, and SF Pro typography).
- While clean, it has higher saturation, cool white surfaces, and sharper contrast than the warm, airy, pastel aesthetic prescribed by Korean Minimal.

---

## 2. Problem Definition & Desired Outcome
Adopt the complete **Korean Minimal** design system across all frontend surfaces, components, and widgets:
1. **Color Palette Transformation**:
   - Canvas / ground: Warm White `#faf9f7` (`--color-warm-white`) with faint cream cast.
   - Primary text & headings: Slate Blue `#3d4a5c` (`--color-slate-blue`).
   - Cards & surfaces: Soft White `#ffffff` with hairline 1px border at `rgba(61, 74, 92, 0.10)`.
   - Accents: Low-saturation pastels — Blush `#d4a5a5` (`rgba(212,165,165,0.12)` beds), Sage `#a8c5b8`, Sand `#e8d4b8`, and Olive `#b9b08a`.
   - Subtle elevation: `0 2px 8px rgba(61, 74, 92, 0.04)` on cards, lifting to `0 6px 20px rgba(61, 74, 92, 0.07)` on hover.
2. **Typography Strict Invariants**:
   - Font family: `Pretendard`, -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', system-ui, sans-serif.
   - Weights: 300 (display), 400 (body/heading), 500 (labels/subheadings).
   - Prohibitions strictly enforced: **No uppercase transformations (`text-transform: uppercase` removed)**, **no wide letter tracking**, generous line heights ($1.75$ for body, $1.4$ for headings).
3. **Component Restyling**:
   - **Soft Buttons**: Slate blue fill (`#3d4a5c`), warm white text (`#faf9f7`), 16px radius, no border, no shadow, 14px 28px padding, 400ms ease transition.
   - **Breathing Cards**: 24px border radius, 24–32px padding, 1px hairline border at `rgba(61, 74, 92, 0.10)`.
   - **Gentle Inputs**: 16px radius, 1px border at `rgba(61, 74, 92, 0.12)`, 35% placeholder, 3px blush focus ring `rgba(212, 165, 165, 0.15)`.
   - **Pastel Chips & Segmented Controls**: 999px fully rounded pills on 12% pastel grounds (blush/sage/sand) with slate text, active state at 22%.

---

## 3. Dependency & File Inspection
### Files to Modify in `solar-web/`:
- `src/styles/tokens.css`: Core design tokens, Korean Minimal palette, Pretendard font stack, radius scales, soft buttons, breathing cards, gentle inputs, and pastel chips.
- `index.html`: Google Fonts / CDN preconnect for Pretendard webfont.
- `src/App.tsx`: Header brand, segmented view switcher, and layout styling aligned with warm white canvas.
- `src/components/SiteInputPanel.tsx`: Gentle inputs, soft primary buttons, and pastel chip sample sites.
- `src/components/QuoteReportPanel.tsx`: Pastel metric chips, soft executive cards, and sage-accented savings pills.
- `src/components/Map2DViewer.tsx`: Translucent pastel map control HUD and warm white map borders.
- `src/components/PanelCADTable.tsx`: Pastel solar access tier chips (`#a8c5b8` sage for $>65\%$, `#e8d4b8` sand for $60-65\%$, `#d4a5a5` blush for $<60\%$).

---

## 4. Impact Analysis
- **Zero Breaking Logic Changes**: Pure CSS design system refactoring; all state, APIs, calculations, MapLibre layers, and Three.js 3D meshes remain 100% intact.
- **Accessibility & Contrast**: Slate blue (`#3d4a5c`) on Warm White (`#faf9f7`) yields a contrast ratio of **6.2:1**, comfortably exceeding WCAG AA standards ($4.5:1$).

---

## 5. Phased Implementation Roadmap

### Phase 1: Design Tokens & Base Theme (`tokens.css` & `index.html`)
- Inject Pretendard font and establish Korean Minimal CSS custom properties.
- Define Breathing Card (`.card`), Soft Button (`.btn`, `.btn-primary`), Gentle Input, and Pastel Chips.
- Eliminate all uppercase and wide tracking text rules.

### Phase 2: Form & Navigation Controls (`SiteInputPanel.tsx` & `App.tsx`)
- Adapt topbar to Warm White translucent blur with Slate Blue text.
- Update Segmented Control to pastel rounded capsules.
- Restyle Site Details inputs, dropdowns, and "Analyze Site" primary soft button.

### Phase 3: Quotation Widgets & Dashboard Components (`QuoteReportPanel.tsx`, `PanelCADTable.tsx`, etc.)
- Style KPI metric cards with soft pastel grounds (sage for financial savings, sand for roof area, blush for loss metrics).
- Restyle CAD table chips and elevation cross-section.
- Run automated tests (`npm test`) and typechecks (`npx tsc`).

---

## 6. Acceptance Criteria
- [ ] Canvas is warm white (`#faf9f7`), cards are soft white (`#ffffff`) with 24px radius and 1px hairline border at 10% slate.
- [ ] Primary buttons feature Slate Blue fill (`#3d4a5c`) with Warm White text and 16px radius.
- [ ] No uppercase typography and no wide tracking across the entire application.
- [ ] Accents exclusively utilize Blush (`#d4a5a5`), Sage (`#a8c5b8`), Sand (`#e8d4b8`), and Olive (`#b9b08a`).
- [ ] All tests pass (`npm test`) with zero TypeScript errors.
