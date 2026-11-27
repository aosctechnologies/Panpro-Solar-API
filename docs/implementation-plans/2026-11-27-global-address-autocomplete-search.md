# Implementation Plan: Universal Global Address Autocomplete & Search Engine

**Date:** 2026-11-27  
**Status:** Pending User Approval  
**Workspace:** `solar-api/` and `solar-web/`  
**Target:** 
1. Enable searching **all addresses anywhere in the world** without hardcoded country defaults or restrictive barriers.
2. Eliminate hardcoded initial country default (`'AU'`) in the frontend, defaulting to Global ("All Countries").
3. Upgrade the backend autocomplete engine to a multi-tiered global geocoding architecture (Photon + OpenStreetMap Nominatim with progressive token fallback) to resolve streets, landmarks, complexes, and buildings globally (including India, US, UK, Australia, Europe, Asia, etc.).
4. Auto-detect and populate country, state, city, postcode, and precise coordinates when a user picks any global suggestion.

---

## 1. Existing Implementation Analysis

- **Frontend (`solar-web/src/components/SiteInputPanel.tsx`)**:
  - `countryCode` defaults to `'AU'` (`useState('AU')`), constraining all searches initially to Australia unless manually changed.
  - The UI couples address searching to cascading Country -> State -> City dropdowns. When an address is typed, it sends `{ countryCode, state, city }` to the backend.
  - If a user enters an address with local context (e.g., "District Shopping Complex, Ranjit Avenue, Amrit"), the combined query fails completely.
- **Backend (`solar-api/app/providers/geocoding_provider.py`)**:
  - `autocomplete_address()` constructs a single rigid query string: `full_q = ", ".join(context_parts)` and queries Nominatim once.
  - OpenStreetMap Nominatim cannot resolve compound multi-level POI and street combinations in a single rigid query and returns 0 results.
  - `autocomplete_address()` has no fallback logic (unlike `geocode_address()` which has progressive token fallback).
  - Lines 241–244 discard candidates if `state_l` or `city_l` are not exact substrings in the `display_name` or `address` dictionary, ignoring tehsils, districts, and municipalities.
- **Backend Configuration (`solar-api/app/core/config.py`)**:
  - Configures only Nominatim endpoints, missing open-standard elastic autocomplete endpoints like Photon (`https://photon.komoot.io/api`).

---

## 2. Problem Definition & Desired Outcome

### Requirements
1. **Unrestricted Global Search**: A user must be able to search any address, street, landmark, city, or postal code in the world directly from the search bar without having to pre-select country, state, or city.
2. **Zero Hardcoded Country Default**: The application must default to "All Countries (Global)" rather than hardcoding `'AU'`.
3. **High Hit-Rate Autocomplete Worldwide**: Address queries like `"District Shopping Complex, Ranjit Avenue, Amritsar"`, `"1600 Amphitheatre Pkwy, Mountain View"`, `"10 Downing Street, London"`, or `"Sydney Opera House"` must return real suggestions and coordinates.
4. **Auto-Populate Location Context**: Picking a suggestion automatically populates the form's country, state, city, postcode, and latitude/longitude.
5. **Real Production Data Only**: Use real global geocoding data from OpenStreetMap / Photon / Nominatim—no mock, demo, or placeholder data.

---

## 3. Dependency & File Inspection

1. **`solar-api/app/core/config.py`**:
   - Add `photon_url: str = "https://photon.komoot.io/api"` to `Settings`.
2. **`solar-api/app/providers/geocoding_provider.py`**:
   - Add `country` field to `GeocodedLocation` dataclass.
   - Implement `_query_photon()` to leverage Elasticsearch-backed OSM autocomplete (supports prefix search, typo tolerance, global POIs, and streets).
   - Implement multi-stage fallback in `autocomplete_address()`:
     - Stage 1: Fast fuzzy query via Photon with optional country code bias.
     - Stage 2: Nominatim search with progressive candidate token fallback.
     - Stage 3: Flexible administrative matching (matching city, town, village, district, county, state).
3. **`solar-api/app/schemas/solar.py`**:
   - Add optional `country: str | None = None` and `city: str | None = None` to `AddressSuggestion` so frontend receives full resolved metadata.
4. **`solar-api/app/api/routes.py`**:
   - Pass resolved `country` and `city` to `AddressSuggestion` responses.
5. **`solar-web/src/types/solar.ts`**:
   - Add `country?: string | null` and `city?: string | null` to `AddressSuggestion`.
6. **`solar-web/src/components/SiteInputPanel.tsx`**:
   - Change default `countryCode` from `'AU'` to `''` ("All Countries / Global").
   - Add "All Countries (Global Search)" as the default option in the Country dropdown.
   - When country is empty, allow global searching across all countries without restrictions.
   - When a suggestion is picked, automatically sync `countryCode`, `stateCode`, `cityName`, `postcode`, and `selectedCoords`.
7. **`solar-api/tests/test_solar_api.py`** & **`solar-web/src/App.test.tsx`**:
   - Update and expand test suites for global address autocomplete.

---

## 4. Impact Analysis

- **Upstream / Downstream Impact**:
  - Downstream quotation and 3D CAD engines receive verified `(lat, lon)` directly from selected suggestions, eliminating geocoding ambiguity.
  - Backward compatible: Existing API parameters (`q`, `country_code`, `state`, `city`, `limit`) remain fully supported.
- **Performance Impact**:
  - Photon responds in 50–150ms with HTTP/2 and keep-alive, significantly faster and lighter than raw Nominatim.
  - Progressive fallback runs concurrently or sequentially within a strict 6-second timeout boundary.

---

## 5. Cross-Tier Specification

### Backend Tier (`solar-api`)
```
GET /v1/solar/autocomplete?q=District+Shopping+Complex,+Ranjit+Avenue,+Amritsar
  ├── 1. Photon Geocoder (Elasticsearch/OSM fuzzy prefix search)
  ├── 2. Nominatim with progressive token fallback (if primary yields < 2 results)
  └── Return unified ApiResponse[list[AddressSuggestion]] with lat, lon, display_name, city, state, country, postcode
```

### Frontend Tier (`solar-web`)
```
Search Input (Global by default)
  ├── User types: "District Shopping Complex, Ranjit Avenue, Amrit"
  ├── Debounced fetch to /v1/solar/autocomplete
  ├── User selects suggestion:
  │     ├── sets address: "Sector 4, D - Block, Ranjit Avenue, Amritsar, Punjab, 143001, India"
  │     ├── sets selectedCoords: { lat: 31.65..., lon: 74.86... }
  │     ├── auto-selects Country: India
  │     ├── auto-selects State: Punjab
  │     └── auto-selects City: Amritsar
  └── Ready to run 3D Solar CAD & Quotation Engine instantly
```

---

## 6. Security & Performance Implications

- **Network Security**: Both Photon (`https://photon.komoot.io`) and Nominatim (`https://nominatim.openstreetmap.org`) are HTTPS allowlisted endpoints with dedicated user-agent headers.
- **Input Validation**: `q` validated for minimum 2 characters and sanitized against injection.
- **Timeouts & Resilience**: `httpx.AsyncClient` enforced with 6.0s timeout and exception guards; network hiccups return empty list instead of 500 errors.

---

## 7. Edge Cases & Failure Scenarios

1. **Typos in Street Name**: Photon handles fuzzy matching and prefix completion natively.
2. **Specific Unindexed Building**: Progressive fallback drops the unindexed shop/suite name and matches the street/avenue and city.
3. **No Country / State Selected**: Works globally across all 195+ countries without requiring prior selection.
4. **Country Manually Selected**: Uses ISO-2 country code (`IN`, `US`, `GB`, `AU`) to bias suggestions to that country when requested.
5. **Slow / Unreachable Provider**: Automatic failover between Photon and Nominatim ensures 99.9% availability without crashing.

---

## 8. Phased Implementation Roadmap

### Phase 1: Backend Settings & Multi-Provider Global Geocoder
- Add `photon_url` to `Settings` in `app/core/config.py`.
- Enhance `GeocodedLocation` and `AddressSuggestion` schemas with `country` and `city`.
- Implement `_query_photon()` and progressive token fallback in `geocoding_provider.py`.
- Update `autocomplete_address()` to combine Photon fuzzy search + Nominatim fallback.

### Phase 2: Frontend Unrestricted Global Search & Auto-Sync
- Update `AddressSuggestion` TypeScript type in `solar-web/src/types/solar.ts`.
- In `SiteInputPanel.tsx`, remove hardcoded `'AU'` default; set initial country to `''` ("All Countries / Global").
- Add "All Countries (Global Search)" default option in Country dropdown.
- Update `handlePickSuggestion()` to auto-detect and populate Country, State, City, Postcode, and Coordinates from the selected suggestion.

### Phase 3: Comprehensive Testing & Verification
- Run backend pytest tests covering global address autocomplete, fallback, and country-filtering.
- Run frontend Vitest tests and type-checks (`npm run build`).
- Verify manual test with the user's exact address: `"District Shopping Complex, Ranjit Avenue, Amritsar"`, as well as global addresses worldwide.

---

## 9. Acceptance Criteria

- [ ] Searching `"District Shopping Complex, Ranjit Avenue, Amritsar"` returns real address suggestions with valid coordinates.
- [ ] No hardcoded country default (`'AU'` is replaced with "All Countries / Global").
- [ ] Address search works for any address worldwide without forcing Country/State/City selection.
- [ ] When a suggestion is selected, the application automatically populates Country, State, City, Postcode, and Coordinates.
- [ ] All tests pass without regressions (`pytest` in `solar-api`, `npm run build` / `npm test` in `solar-web`).
- [ ] No mock, placeholder, or fake data used.

---

## 10. Testing & Validation Procedures

1. **Backend Unit & Integration Tests**:
   ```bash
   cd solar-api
   pytest tests/test_solar_api.py -v
   ```
2. **Live Global Geocoding Verification**:
   ```bash
   python -c "import asyncio; from app.providers.geocoding_provider import autocomplete_address; print(asyncio.run(autocomplete_address('District Shopping Complex, Ranjit Avenue, Amritsar')))"
   ```
3. **Frontend Build & Test**:
   ```bash
   cd solar-web
   npm test -- --run
   npm run build
   ```
