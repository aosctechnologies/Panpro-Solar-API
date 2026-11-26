# Implementation Plan: Dynamic Australian Utility Tariff Feeds (All 8 States & Territories)

**Date:** 2026-11-26  
**Status:** Implemented & Verified  
**Workspace:** `solar-api/` (FastAPI Backend) & `solar-web/` (React + Vite Frontend)

---

## 1. Existing Implementation Analysis

1. **Backend Tariff & Quote Logic (`solar-api`):**
   - [app/schemas/solar.py](../../solar-api/app/schemas/solar.py): `QuoteRequest` accepts flat scalars `electricity_rate` (default `0.22`) and `feed_in_tariff` (default `0.08`).
   - [app/services/quote_engine.py](../../solar-api/app/services/quote_engine.py): `build_quote` computes `year1_savings = self_consumed * req.electricity_rate + exported * req.feed_in_tariff`.
   - [app/providers/geocoding_provider.py](../../solar-api/app/providers/geocoding_provider.py): `geocode_address`, `reverse_geocode`, and `autocomplete_address` call OpenStreetMap Nominatim with `addressdetails=1`, but `GeocodedLocation` currently discards `address.postcode` and `address.state`.
   - [app/api/routes.py](../../solar-api/app/api/routes.py): Already `594` lines; new tariff routes must live in a dedicated router module to adhere to the 500–600 line modularity limit.
2. **Frontend Form & Quote Display (`solar-web`):**
   - [src/components/SiteInputPanel.tsx](../../solar-web/src/components/SiteInputPanel.tsx): Defaults to `countryCode = 'AU'` and `currency = 'AUD'`, uses `country-state-city` for State/City selection (which includes all 8 Australian states/territories), and hardcodes `electricityRate = '0.28'` and `feedInTariff = '0.07'`. Currently `608` lines; new UI controls must be extracted into a dedicated component.

---

## 2. Verified Live Data Sources Across All 8 States & Territories

Australia operates two distinct regulatory models, and **every state/territory has been verified live (`200 OK`)**:

1. **NEM Jurisdictions (`NSW`, `VIC`, `QLD`, `SA`, `ACT`, `TAS`) — CDR Energy Made Easy Gateway:**
   - Base URL: `https://cdr.energymadeeasy.gov.au/{brand}/cds-au/v1/energy/plans` and `/energy/plans/{planId}` (public CDR Product Reference Data; no auth required).
   - Verified retailers & distributors per state:
     - **NSW** (`Ausgrid`, `Endeavour`, `Essential Energy`, `Essential Energy Far West`): `agl`, `origin`, `energyaustralia`, `red-energy`, `actewagl`
     - **VIC** (`Citipower`, `Powercor`, `Jemena`, `AusNet Services (electricity)`, `United Energy`): `agl`, `origin`, `energyaustralia`
     - **QLD** (`Energex` SE QLD + `Ergon` regional/remote QLD): `agl`, `origin`, `red-energy`, **`ergon`**
     - **SA** (`SA Power Networks`): `agl`, `red-energy`
     - **ACT** (`Evoenergy`): `actewagl`, `red-energy`
     - **TAS** (`TasNetworks`): **`aurora`**
2. **Non-NEM Jurisdictions (`WA`, `NT`) — Official State-Regulated Utility Tariff Feeds:**
   - **WA (`Western Power` SWIS / `Horizon Power` regional):** WA is outside the federal CDR Energy regime; live regulated rates are published directly on Synergy (`https://www.synergy.net.au/Your-home/Energy-plans/Home-Plan-A1` and `.../Distributed-Energy-Buyback-Scheme`, verified `200 OK`, `33.2621 c/kWh` & `119.2419 c/day`). Under WA's Uniform Tariff Policy, Horizon Power's A2 residential rate aligns with Synergy A1.
   - **NT (`Power and Water` / `Jacana Energy`):** NT is outside the federal CDR Energy regime; live regulated residential & business rates + solar FiT are published on Jacana Energy (`https://jacanaenergy.com.au/residential/pricing` and `/business/pricing`, verified `200 OK`, `31.6788 c/kWh` & `62.45 c/day` residential).

---

## 3. Goals & Non-Functional Requirements

- **Nationwide Coverage (All 8 States/Territories):** Support `NSW`, `VIC`, `QLD`, `SA`, `WA`, `TAS`, `ACT`, and `NT` seamlessly through one unified tariff interface, covering metro suburbs, cities, regional towns, and remote areas.
- **No Fabricated Data:** Never substitute mock or hardcoded business tariffs when an upstream feed fails. Use cached verified live data within TTL, and return explicit structured errors or clearly flagged state-level fallback medians when a remote off-grid postcode has zero matches.
- **Fast Response & Rate-Limit Protection:** Two-tier caching (in-memory + disk JSON cache under `TARIFF_CACHE_DIR`, `TTL = 6 hours`) with per-source async locks so lookups resolve in milliseconds.
- **Backward Compatibility & UI Consistency:** Keep manual `electricity_rate` and `feed_in_tariff` overrides functional, and preserve the existing Korean Minimal design system in `solar-web` without redesigning unrelated screens.

---

## 4. File Inventory (Planned Additions & Targeted Edits)

### Backend (`solar-api/`)
- `app/core/config.py` & `.env.example` — Add CDR gateway URLs, Synergy/Jacana regulated tariff URLs, cache TTL, and cache directory settings.
- `app/providers/geocoding_provider.py` — Extract optional `postcode` and `state` in `GeocodedLocation` across forward, reverse, and autocomplete lookups.
- `app/schemas/solar.py` — Add optional `postcode` and `state` to `AddressSuggestion`, plus optional `tariff_plan_id` / `tariff_source` / `daily_supply_charge` metadata on `QuoteRequest`.
- `app/schemas/tariff.py` *(New)* — Pydantic v2 schemas supporting all 8 AU states/territories (`NSW`, `VIC`, `QLD`, `SA`, `WA`, `TAS`, `ACT`, `NT`), normalized tariff summaries, TOU/single-rate breakdown, and lookup responses.
- `app/providers/au_cdr_tariff_provider.py` *(New)* — Async CDR client for the 6 NEM states (`NSW`, `VIC`, `QLD`, `SA`, `ACT`, `TAS`), handling `includedPostcodes`/`excludedPostcodes`, distributors, GST, and single-rate/TOU normalization.
- `app/providers/au_regulated_tariff_provider.py` *(New)* — Live HTML/table parser + cache for non-NEM state-regulated utilities: **WA** (`Synergy` A1 + DEBS/REBS, covering `Western Power` & `Horizon Power` Uniform Tariff) and **NT** (`Jacana Energy` residential/business flat + TOU + FiT).
- `app/services/au_tariff_service.py` *(New)* — Unified state/postcode/coordinate router combining CDR (`NSW/VIC/QLD/SA/ACT/TAS`) and regulated feeds (`WA/NT`) with two-tier TTL cache and Nominatim city/suburb-to-postcode resolution.
- `app/api/tariff_routes.py` *(New)* — Dedicated FastAPI router (`GET /v1/tariffs/au/lookup`, `GET /v1/tariffs/au/plans/{brand}/{plan_id}`).
- `app/main.py` — Mount `tariff_routes.router`.
- `app/services/quote_engine.py` — Record live tariff/plan attribution in `assumptions_used`.
- `tests/test_au_tariffs.py` *(New)* — Unit and route tests covering all 8 states/territories, regional QLD (`Ergon`), `TAS` (`Aurora`), `ACT` (`ActewAGL`), `WA` (`Synergy`), `NT` (`Jacana`), caching, and error handling.

### Frontend (`solar-web/`)
- `src/types/tariff.ts` *(New)* — TypeScript interfaces matching backend tariff lookup/plan schemas across all 8 AU states/territories.
- `src/types/solar.ts` — Add optional `postcode`/`state` on `AddressSuggestion` and optional tariff metadata on `QuoteRequest`.
- `src/api/tariffClient.ts` *(New)* — Typed fetch helpers for `/v1/tariffs/au/lookup` and `/v1/tariffs/au/plans/{brand}/{plan_id}`.
- `src/components/AuTariffControl.tsx` *(New)* — Compact tariff status bar, local median vs. live plan dropdown, loading/error states, and automatic sync to `electricityRate` / `feedInTariff`.
- `src/components/SiteInputPanel.tsx` — Integrate `AuTariffControl` for all AU states/territories (`NSW`, `VIC`, `QLD`, `SA`, `WA`, `TAS`, `ACT`, `NT`) and pass `state`, `city`, selected suggestion `postcode`, or `lat`/`lon`.
- `src/components/AuTariffControl.test.tsx` *(New)* — Component & integration tests for AU-wide tariff auto-population and error states.

---

## 5. Phased Implementation Roadmap

### Phase 1: Config, Schemas & Geocoding Postcode Extraction (`solar-api`)
1. Add CDR and regulated WA/NT tariff URLs plus cache configuration to `app/core/config.py` and `.env.example`.
2. Update `geocoding_provider.py` so `geocode_address`, `reverse_geocode`, and `autocomplete_address` extract `postcode` and `state` from Nominatim `address` payloads.
3. Update `AddressSuggestion` in `app/schemas/solar.py` and create `app/schemas/tariff.py` supporting all 8 AU state/territory codes (`NSW`, `VIC`, `QLD`, `SA`, `WA`, `TAS`, `ACT`, `NT`).

### Phase 2: Live Tariff Providers (CDR + WA/NT Regulated) & Caching (`solar-api`)
1. Build `app/providers/au_cdr_tariff_provider.py` querying `cdr.energymadeeasy.gov.au` across `agl`, `origin`, `energyaustralia`, `red-energy`, `ergon` (regional QLD), `actewagl` (ACT), and `aurora` (TAS).
2. Build `app/providers/au_regulated_tariff_provider.py` fetching and parsing live regulated tariffs for **WA** (`Synergy` Home Plan A1 + DEBS/REBS) and **NT** (`Jacana Energy` residential/business + FiT).
3. Build `app/services/au_tariff_service.py` with two-tier memory + disk JSON TTL caching, Nominatim suburb/city/coords-to-postcode resolution, `includedPostcodes`/`excludedPostcodes` matching, and state distributor fallback.

### Phase 3: Tariff API Router & Quote Engine Integration (`solar-api`)
1. Create `app/api/tariff_routes.py` exposing `GET /v1/tariffs/au/lookup` and `GET /v1/tariffs/au/plans/{brand}/{plan_id}`, and mount it in `app/main.py`.
2. Update `QuoteRequest` and `quote_engine.py` to log applied live tariff plan metadata in `assumptions_used` while keeping manual overrides intact.

### Phase 4: Frontend Live Tariff Selector (`solar-web`)
1. Add `src/types/tariff.ts` and `src/api/tariffClient.ts`.
2. Build `src/components/AuTariffControl.tsx` matching existing `tokens.css` styling and supporting all 8 AU states/territories (`NSW`, `VIC`, `QLD`, `SA`, `WA`, `TAS`, `ACT`, `NT`), normalizing `country-state-city` state codes/names (`WA`, `TAS`, `ACT`, `NT`, etc.).
3. Wire `AuTariffControl` into `SiteInputPanel.tsx` cleanly without exceeding file length limits.

### Phase 5: Verification & Testing
1. Add backend unit & FastAPI route tests in `solar-api/tests/test_au_tariffs.py` covering all 8 states/territories.
2. Run `pytest`, `ruff check`, and `mypy` in `solar-api`.
3. Add frontend Vitest tests (`AuTariffControl.test.tsx`) and run `npm run typecheck` and `npm test` in `solar-web`.
4. Run live smoke checks against `/v1/tariffs/au/lookup` across all 8 states/territories (`NSW`, `VIC`, `QLD` metro + regional, `SA`, `WA` metro + regional, `TAS`, `ACT`, `NT`).
