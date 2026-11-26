# Implementation Plan — Card Header Toggle, Currency Dropdown & Form Controls Harmonization

**Date**: 2026-11-26  
**Feature**: Card Header Toggle, Currency Combobox & Card Form Controls Polish  
**Status**: In Progress  

---

## 1. Existing Implementation Analysis
- In `solar-web/src/components/SiteInputPanel.tsx`, the card header uses a flex row `justifyContent: space-between` containing `<h2>Site Details — Panpro Solar API</h2>` (~240px wide) and a custom inline toggle pill (~140px wide). In a sidebar content width of 332px, this forces the heading to wrap into two lines and squeezes `"lat / lon"` into three vertical lines (`lat` / `/` / `lon`).
- In `solar-web/src/components/CurrencySelect.tsx`, the closed combobox trigger attempts to display both a badge `{selectedCurrency.code} ({selectedCurrency.symbol})` and the full `{selectedCurrency.name}` in a 160px column. With no `whiteSpace: nowrap`, `"AUD ($)"` breaks onto two lines, swelling the trigger box to ~62px height (vs 42px for adjacent inputs). Beside it, `"Australian Dollar"` is truncated to `"Australian D..."`.
- The dropdown popover in `CurrencySelect.tsx` is pinned to `left: 0; right: 0;`, restricting it to the narrow 160px cell width, which crushes the search input and list item labels.

---

## 2. Problem Definition & Desired Outcome
1. **Card Header & Toggle Button**:
   - The title `Site Details — Panpro Solar API` must have full breathing room on one clean row.
   - The mode toggle (`Address` vs `Coordinates (Lat / Lon)`) must be an accessible, full-width segmented control (`.segmented-control`) placed directly beneath the heading, with `whiteSpace: 'nowrap'` and equal 50% flex widths.
2. **Currency Combobox Trigger**:
   - The trigger button height must strictly match adjacent inputs (`height: 42px`, `padding: 0 14px`, `boxSizing: border-box`).
   - The closed state must cleanly display the active currency code and symbol: e.g. **`AUD ($)`** on a single line with `whiteSpace: nowrap`, accompanied by a subtle slate down-chevron.
3. **Dropdown Menu Flyout**:
   - The dropdown popover must have `minWidth: 280px` (or `width: 280px`), positioned `right: 0` so it anchors neatly without exceeding the card boundary or being cramped by the 160px column.
   - Generous search field and clean list items displaying `AUD ($) — Australian Dollar` with highlight styling for the selected item.
4. **Form Controls Harmonization**:
   - Ensure all inputs, selects, and comboboxes in `SiteInputPanel` share identical 42px heights, `var(--radius-inputs)` (16px), consistent focus rings, and proper Korean Minimal font tokens.

---

## 3. Dependency & File Inspection
- `solar-web/src/components/SiteInputPanel.tsx`: Re-layout card header with full-width segmented control; align grid styling.
- `solar-web/src/components/CurrencySelect.tsx`: Fix trigger dimensions, remove wrapped badge, expand menu to 280px.
- `solar-web/src/styles/tokens.css`: Ensure `.segmented-item` has `white-space: nowrap` and uniform input styling.

---

## 4. Phased Implementation Roadmap
- **Phase 1**: Update `tokens.css` with `white-space: nowrap` on `.segmented-item` and ensure crisp 42px input line heights.
- **Phase 2**: Refactor `CurrencySelect.tsx`:
  - Enforce `height: 42px`, `whiteSpace: 'nowrap'`, clean display of `AUD ($)`.
  - Update dropdown container to `minWidth: 280px`, `right: 0`, z-index 100.
- **Phase 3**: Refactor `SiteInputPanel.tsx`:
  - Re-structure card header with dedicated `<h2>` row and full-width `.segmented-control` below.
  - Set mode options: `Address` and `Coordinates (Lat / Lon)` with `flex: 1`, centered, `whiteSpace: nowrap`.
- **Phase 4**: Verification & Testing:
  - Run `npx.cmd tsc --noEmit` to verify type safety.
  - Run `npm.cmd test -- --run` to verify all frontend tests pass.
  - Check browser rendering.

---

## 5. Acceptance Criteria
1. Title `Site Details — Panpro Solar API` renders cleanly on one line without breaking.
2. Mode toggle renders as a full-width pill capsule with `Address` and `Coordinates (Lat / Lon)` on one line each.
3. Currency input box height matches the `Monthly Usage (kWh)` input exactly (42px).
4. Currency displays `AUD ($)` cleanly on a single line without wrapping or cut-off text.
5. Currency dropdown opens to a spacious 280px popover allowing comfortable search and readability of all currency names.
6. 100% passing automated test suite with zero TypeScript errors.
