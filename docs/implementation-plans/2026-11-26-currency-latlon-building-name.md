# Implementation Plan: Currency Selection, Clean Initial State, and Lat/Lon Building Name Detection

**Date:** 2026-11-26  
**Status:** Approved by User  
**Workspace:** `solar-api/` (Backend service) & `solar-web/` (Frontend React)

---

## 1. Existing Implementation Analysis
1. **Currency**: Currently a plain text input in `SiteInputPanel.tsx` defaulting to `"USD"`. There is no dropdown or searchable suggestion mechanism.
2. **Hardcoded Addresses**: `SiteInputPanel.tsx` contains `SAMPLE_SITES` (Paris, Belconnen, Amritsar) and pre-populates country `'FR'`, state `'IDF'`, city `'Paris'`, and address `'1 Rue Maître Albert...'`.
3. **Lat/Lon Coordinate Queries**:
   - In `routes.py` line 65: When `lat` and `lon` are passed, `resolved_address` is left as `None` because reverse geocoding is never called.
   - Building names (e.g., from Nominatim or OSM `name` tags) are completely ignored and never returned in `location`.
   - `HOME_MATCH_MAX_M = 20.0` in `osm_provider.py` and `openfreemap_provider.py` is too restrictive when coordinates are clicked near or slightly outside a building centroid, causing false fallback to a $10\text{m} \times 10\text{m}$ placeholder target box.
   - If `openfreemap_provider` returns `placeholder-target` but has neighboring buildings, `osm_provider.py` fails to fall back to Overpass.

---

## 2. Problem Definition & Desired Outcome
1. **Default Currency AUD & Searchable Combobox**:
   - Default currency to `AUD` (Australian Dollar).
   - Provide an intelligent, searchable currency combobox with world currencies (code, name, symbol), filtering live as the user types.
2. **Clean Starting State**:
   - Remove `SAMPLE_SITES` and pill buttons.
   - Start with blank address and clean country defaulting to Australia (`AU`).
3. **Lat/Lon Reverse Geocoding, Accurate Building Match & Name Display**:
   - Implement `reverse_geocode(lat, lon)` using Nominatim `/reverse`.
   - Extract building name from Nominatim (`name`, `building`, `amenity`, `shop`) or OSM `name` tag.
   - Expand candidate building match radius to $40\text{m}$ and ensure fallback to Overpass if OFM yields a placeholder.
   - Return `building_name` in `location` response payload and GeoJSON target properties.
   - Display `building_name` prominently in the web interface (topbar and above the map).

---

## 3. Dependency & File Inspection
### Backend (`solar-api/`):
- `app/providers/geocoding_provider.py`: Implement `reverse_geocode(lat: float, lon: float) -> GeocodedLocation` (with `building_name: str | None`).
- `app/providers/osm_provider.py`: Add `name: str | None` to `OsmBuilding`, increase `HOME_MATCH_MAX_M = 40.0`, fix fallback logic when target is placeholder.
- `app/providers/openfreemap_provider.py`: Increase `HOME_MATCH_MAX_M = 40.0`.
- `app/api/routes.py`: Call `reverse_geocode(lat, lon)` when `req.lat` and `req.lon` are supplied; include `building_name` in location payload.
- `tests/test_solar_api.py`: Test reverse geocoding and lat/lon coordinate queries.

### Frontend (`solar-web/`):
- `src/components/CurrencySelect.tsx`: **New Component** — Searchable currency combobox with ISO-4217 currencies and AUD default.
- `src/components/SiteInputPanel.tsx`: Remove sample sites, default to AUD and AU country, integrate `CurrencySelect`.
- `src/App.tsx`: Display building name in header and map section.
- `src/App.test.tsx`: Update tests to match clean initial state.

---

## 4. Phased Implementation Roadmap

### Phase 1: Backend Reverse Geocoding & Building Lock-on (`solar-api`)
- Implement `reverse_geocode` in `geocoding_provider.py`.
- Update `OsmBuilding` to store `name`.
- Expand match radius to $40\text{m}$ and fix Overpass fallback when target is placeholder.
- Integrate reverse geocoding in `routes.py` for coordinate queries.

### Phase 2: Frontend Currency Combobox & Clean State (`solar-web`)
- Create `CurrencySelect.tsx` with full currency catalog and live search.
- Clean up `SiteInputPanel.tsx` (remove sample site pills, blank address start, AUD default).

### Phase 3: Display Building Name in UI (`solar-web`)
- Update `App.tsx` and quotation headers to render `building_name` prominently when available.

### Phase 4: Testing & End-to-End Verification
- Run backend pytest suite on `solar-api`.
- Run frontend vitest and TypeScript checks on `solar-web`.
- Verify coordinate queries return the real building and building name.
