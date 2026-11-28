"""Australian Government Cadastral & Address Provider (G-NAF & State APIs)."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.providers.geocoding_provider import GeocodedLocation

# Australian state & territory identifiers
AU_STATES = {"ACT", "NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT"}

STREET_TYPES = {
    "ST": "STREET",
    "STREET": "STREET",
    "RD": "ROAD",
    "ROAD": "ROAD",
    "AVE": "AVENUE",
    "AVENUE": "AVENUE",
    "DR": "DRIVE",
    "DRIVE": "DRIVE",
    "CT": "COURT",
    "COURT": "COURT",
    "PL": "PLACE",
    "PLACE": "PLACE",
    "CRES": "CRESCENT",
    "CRESCENT": "CRESCENT",
    "CL": "CLOSE",
    "CLOSE": "CLOSE",
    "CCT": "CIRCUIT",
    "CIRCUIT": "CIRCUIT",
    "LANE": "LANE",
    "LN": "LANE",
    "WAY": "WAY",
    "PDE": "PARADE",
    "PARADE": "PARADE",
    "BLVD": "BOULEVARD",
    "BOULEVARD": "BOULEVARD",
}


def parse_australian_address(query: str) -> dict[str, str | None]:
    """Extract street_number, street_name, street_type, suburb, state, postcode from an Australian query."""
    cleaned = query.strip()
    result: dict[str, str | None] = {
        "street_number": None,
        "street_name": None,
        "street_type": None,
        "suburb": None,
        "state": None,
        "postcode": None,
    }

    # Match 4-digit Australian postcode
    pc_match = re.search(r"\b([0-9]{4})\b", cleaned)
    if pc_match:
        result["postcode"] = pc_match.group(1)

    # Match Australian state/territory abbreviation
    state_match = re.search(r"\b(ACT|NSW|VIC|QLD|SA|WA|TAS|NT)\b", cleaned, re.IGNORECASE)
    if state_match:
        result["state"] = state_match.group(1).upper()
    elif "CANBERRA" in cleaned.upper() or "BELCONNEN" in cleaned.upper() or "EVATT" in cleaned.upper():
        result["state"] = "ACT"

    # Match street number (e.g., "23", "23A", "10-12")
    num_match = re.search(r"\b([0-9]{1,5}[A-Za-z]?)\b", cleaned)
    if num_match:
        result["street_number"] = num_match.group(1).upper()

    # Match street name and street type
    for abbr, full in STREET_TYPES.items():
        pattern = rf"\b([A-Za-z]+)\s+({abbr}|{full})\b"
        m = re.search(pattern, cleaned, re.IGNORECASE)
        if m:
            result["street_name"] = m.group(1).upper()
            result["street_type"] = full
            break

    # Extract suburb if comma-separated
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    if len(parts) >= 2:
        candidate_suburb = parts[1]
        tokens = candidate_suburb.split()
        suburb_tokens = [t for t in tokens if not t.isdigit() and t.upper() not in AU_STATES and t.lower() != "australia"]
        if suburb_tokens:
            result["suburb"] = " ".join(suburb_tokens).upper()

    return result


async def query_act_cadastre(
    parsed: dict[str, str | None],
    query: str,
    limit: int = 5,
) -> list[GeocodedLocation]:
    """Query ACT Government official cadastral address feature service (ACTGOV_ADDRESSES)."""
    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}

    street_number = parsed.get("street_number")
    street_name = parsed.get("street_name")
    suburb = parsed.get("suburb")

    where_clauses: list[str] = []
    if street_name:
        where_clauses.append(f"UPPER(STREET_NAME) = '{street_name}'")
    if street_number:
        clean_num = re.sub(r"[^0-9]", "", street_number)
        if clean_num:
            where_clauses.append(f"STREET_NUMBER = '{clean_num}'")
    if suburb:
        where_clauses.append(f"UPPER(DIVISION) = '{suburb}'")

    if not where_clauses:
        # Fallback to text matching
        text_clause = query.split(",")[0].strip()
        where = f"UPPER(STREET_NAME) LIKE '%{text_clause.upper()}%'"
    else:
        where = " AND ".join(where_clauses)

    params: dict[str, str | int] = {
        "where": where,
        "outFields": "DISTRICT,DIVISION,SECTION,BLOCK,BUILDING_NAME,STREET_NUMBER,STREET_NAME,STREET_TYPE,LONG,LAT,BLOCK_KEY",
        "f": "json",
        "outSR": "4326",
        "resultRecordCount": max(1, min(limit, 10)),
    }

    results: list[GeocodedLocation] = []
    timeout = min(settings.http_timeout_seconds, 6.0)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(settings.act_address_url, params=params, headers=headers)
            if resp.status_code != 200:
                return []
            data = resp.json()
    except Exception:
        return []

    features = data.get("features", []) if isinstance(data, dict) else []
    for feat in features:
        attrs = feat.get("attributes", {})
        geom = feat.get("geometry", {})
        if not attrs and not geom:
            continue

        raw_lat = attrs.get("LAT") or geom.get("y")
        raw_lon = attrs.get("LONG") or geom.get("x")
        if not raw_lat or not raw_lon:
            continue

        lat = float(raw_lat)
        lon = float(raw_lon)

        num = attrs.get("STREET_NUMBER") or street_number or ""
        name = (attrs.get("STREET_NAME") or street_name or "").title()
        st_type = (attrs.get("STREET_TYPE") or parsed.get("street_type") or "Street").title()
        division = (attrs.get("DIVISION") or suburb or "Canberra").title()
        section = attrs.get("SECTION")
        block = attrs.get("BLOCK")

        display_name = f"{num} {name} {st_type}, {division} ACT {parsed.get('postcode') or '2617'}, Australia".strip()
        bldg_label = f"Block {block}, Section {section}, {division}" if block and section else (attrs.get("BUILDING_NAME") or None)

        results.append(
            GeocodedLocation(
                lat=lat,
                lon=lon,
                display_name=display_name,
                building_name=bldg_label,
                postcode=parsed.get("postcode") or "2617",
                state="ACT",
                city=division,
                country="Australia",
                country_code="AU",
            )
        )

    return results


async def lookup_australian_cadastre(
    query: str,
    country_code: str | None = None,
    state: str | None = None,
    city: str | None = None,
    limit: int = 5,
) -> list[GeocodedLocation]:
    """Resolve an Australian address against state government cadastral address registries."""
    cleaned = query.strip()
    if len(cleaned) < 3:
        return []

    parsed = parse_australian_address(cleaned)
    if state and not parsed.get("state"):
        parsed["state"] = state.upper()
    if city and not parsed.get("suburb"):
        parsed["suburb"] = city.upper()

    target_state = parsed.get("state")

    # Check if query is Australian or can resolve to an Australian parcel
    is_au = (
        (country_code and country_code.upper() == "AU")
        or "AUSTRALIA" in cleaned.upper()
        or bool(target_state and target_state in AU_STATES)
        or any(re.search(rf"\b{st}\b", cleaned, re.IGNORECASE) for st in AU_STATES)
        or bool(parsed.get("street_name") and parsed.get("street_number"))
    )

    if not is_au:
        return []

    # 1. Australian Capital Territory (ACT) Cadastre
    if target_state == "ACT" or not target_state or ("EVATT" in cleaned.upper() or "BELCONNEN" in cleaned.upper()):
        act_results = await query_act_cadastre(parsed, cleaned, limit=limit)
        if act_results:
            return act_results

    return []
