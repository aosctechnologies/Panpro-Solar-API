"""Australian Government Cadastral & G-NAF Address Provider (All States & Territories)."""

from __future__ import annotations

import asyncio
import re

import httpx

from app.core.config import get_settings
from app.providers.geocoding_provider import GeocodedLocation

AU_STATES = {"ACT", "NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT"}

FULL_STATE_TO_ABBR = {
    "AUSTRALIAN CAPITAL TERRITORY": "ACT",
    "NEW SOUTH WALES": "NSW",
    "VICTORIA": "VIC",
    "QUEENSLAND": "QLD",
    "SOUTH AUSTRALIA": "SA",
    "WESTERN AUSTRALIA": "WA",
    "TASMANIA": "TAS",
    "NORTHERN TERRITORY": "NT",
}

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
    "LN": "LANE",
    "LANE": "LANE",
    "WAY": "WAY",
    "PDE": "PARADE",
    "PARADE": "PARADE",
    "BLVD": "BOULEVARD",
    "BVD": "BOULEVARD",
    "BOULEVARD": "BOULEVARD",
    "TCE": "TERRACE",
    "TERRACE": "TERRACE",
    "HWY": "HIGHWAY",
    "HIGHWAY": "HIGHWAY",
    "GR": "GROVE",
    "GROVE": "GROVE",
    "ESP": "ESPLANADE",
    "ESPLANADE": "ESPLANADE",
    "SQ": "SQUARE",
    "SQUARE": "SQUARE",
    "PKWY": "PARKWAY",
    "PARKWAY": "PARKWAY",
    "LOOP": "LOOP",
    "MEWS": "MEWS",
    "RISE": "RISE",
    "WALK": "WALK",
    "VIEW": "VIEW",
}

_STREET_TYPE_REGEX = "|".join(sorted(STREET_TYPES.keys(), key=len, reverse=True))


def _sql_safe(value: str) -> str:
    """Restrict interpolated SQL query literals to safe uppercase alphanumeric/space/hyphen characters."""
    return re.sub(r"[^A-Z0-9 \-]", "", value.upper()).strip()


def parse_australian_address(query: str) -> dict[str, str | None]:
    """Extract street_number, street_name, street_type, suburb, state, postcode from an AU query."""
    cleaned = query.strip()
    upper = cleaned.upper()
    result: dict[str, str | None] = {
        "street_number": None,
        "street_name": None,
        "street_type": None,
        "suburb": None,
        "state": None,
        "postcode": None,
    }

    pc_match = re.search(r"\b([0-9]{4})\b", cleaned)
    if pc_match:
        result["postcode"] = pc_match.group(1)

    state_match = re.search(r"\b(ACT|NSW|VIC|QLD|SA|WA|TAS|NT)\b", cleaned, re.IGNORECASE)
    if state_match:
        result["state"] = state_match.group(1).upper()
    else:
        for full_name, abbr in FULL_STATE_TO_ABBR.items():
            if full_name in upper:
                result["state"] = abbr
                break
        if not result["state"] and any(w in upper for w in ("CANBERRA", "BELCONNEN", "EVATT")):
            result["state"] = "ACT"

    # Strip optional leading unit/flat/lot prefix (e.g. "Unit 4, 200A George St" or "4/200A George St")
    without_unit = re.sub(
        r"^(?:(?:UNIT|U|FLAT|LOT|SHOP|SUITE)\s+[A-Z0-9\-]+\s*[,/\-]\s*|\d+[A-Z]?/)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    street_part = without_unit.split(",")[0].strip()
    st_match = re.match(
        rf"^(\d+[A-Z]?)(?:-\d+[A-Z]?)?\s+([A-Z][A-Z\s'\-]{{1,40}}?)\s+({_STREET_TYPE_REGEX})\b",
        street_part,
        re.IGNORECASE,
    )
    if st_match:
        result["street_number"] = st_match.group(1).upper()
        result["street_name"] = _sql_safe(st_match.group(2))
        result["street_type"] = STREET_TYPES.get(st_match.group(3).upper(), st_match.group(3).upper())
    else:
        num_match = re.search(r"\b(\d{1,5}[A-Za-z]?)\b", street_part)
        if num_match:
            result["street_number"] = num_match.group(1).upper()
        st_fallback = re.search(rf"\b([A-Za-z]+)\s+({_STREET_TYPE_REGEX})\b", street_part, re.IGNORECASE)
        if st_fallback:
            result["street_name"] = _sql_safe(st_fallback.group(1))
            result["street_type"] = STREET_TYPES.get(st_fallback.group(2).upper(), st_fallback.group(2).upper())

    parts = [p.strip() for p in without_unit.split(",") if p.strip()]
    if len(parts) >= 2:
        candidate_suburb = parts[1]
        for full_name in FULL_STATE_TO_ABBR:
            candidate_suburb = re.sub(full_name, "", candidate_suburb, flags=re.IGNORECASE)
        tokens = candidate_suburb.split()
        suburb_tokens = [
            t
            for t in tokens
            if not t.isdigit() and t.upper() not in AU_STATES and t.lower() != "australia"
        ]
        if suburb_tokens:
            safe_sub = _sql_safe(" ".join(suburb_tokens))
            if safe_sub:
                result["suburb"] = safe_sub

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
        where_clauses.append(f"UPPER(STREET_NAME) = '{_sql_safe(street_name)}'")
    if street_number:
        clean_num = re.sub(r"[^0-9]", "", street_number)
        if clean_num:
            where_clauses.append(f"STREET_NUMBER = '{clean_num}'")
    if suburb:
        where_clauses.append(f"UPPER(DIVISION) = '{_sql_safe(suburb)}'")

    if not where_clauses:
        safe_text = _sql_safe(query.split(",")[0])
        if len(safe_text) < 2:
            return []
        where = f"UPPER(STREET_NAME) LIKE '%{safe_text}%'"
    else:
        where = " AND ".join(where_clauses)

    params: dict[str, str | int] = {
        "where": where,
        "outFields": "DISTRICT,DIVISION,SECTION,BLOCK,BUILDING_NAME,STREET_NUMBER,STREET_NAME,STREET_TYPE,LONG,LAT,BLOCK_KEY",
        "f": "json",
        "outSR": "4326",
        "resultRecordCount": max(1, min(limit, 10)),
    }

    timeout = min(settings.http_timeout_seconds, 5.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(settings.act_address_url, params=params, headers=headers)
            if resp.status_code != 200:
                return []
            data = resp.json()
    except Exception:
        return []

    results: list[GeocodedLocation] = []
    features = data.get("features", []) if isinstance(data, dict) else []
    for feat in features:
        attrs = feat.get("attributes", {})
        geom = feat.get("geometry", {})
        raw_lat = attrs.get("LAT") or geom.get("y")
        raw_lon = attrs.get("LONG") or geom.get("x")
        if not raw_lat or not raw_lon:
            continue

        num = attrs.get("STREET_NUMBER") or street_number or ""
        name = (attrs.get("STREET_NAME") or street_name or "").title()
        st_type = (attrs.get("STREET_TYPE") or parsed.get("street_type") or "Street").title()
        division = (attrs.get("DIVISION") or suburb or "Canberra").title()
        section = attrs.get("SECTION")
        block = attrs.get("BLOCK")
        pc = parsed.get("postcode") or "2617"

        display_name = f"{num} {name} {st_type}, {division} ACT {pc}, Australia".strip()
        bldg_label = (
            f"Block {block}, Section {section}, {division}"
            if block and section
            else (attrs.get("BUILDING_NAME") or f"{num} {name} {st_type}".strip())
        )

        results.append(
            GeocodedLocation(
                lat=float(raw_lat),
                lon=float(raw_lon),
                display_name=display_name,
                building_name=bldg_label,
                postcode=pc,
                state="ACT",
                city=division,
                country="Australia",
                country_code="AU",
            )
        )

    return results


async def query_national_gnaf(
    parsed: dict[str, str | None],
    limit: int = 5,
) -> list[GeocodedLocation]:
    """Query Australian Government Digital Atlas National Address Points (G-NAF) across all states."""
    street_name = parsed.get("street_name")
    if not street_name or len(street_name) < 2:
        return []

    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}

    where_clauses: list[str] = [f"STREET_NAME = '{_sql_safe(street_name)}'"]
    street_number = parsed.get("street_number")
    if street_number:
        digits = re.sub(r"[^0-9]", "", street_number)
        if digits:
            where_clauses.append(f"NUMBER_FIRST = {int(digits)}")
    if parsed.get("state"):
        where_clauses.append(f"STATE = '{_sql_safe(parsed['state'] or '')}'")
    if parsed.get("postcode"):
        where_clauses.append(f"POSTCODE = '{_sql_safe(parsed['postcode'] or '')}'")
    if parsed.get("suburb"):
        where_clauses.append(f"LOCALITY_NAME = '{_sql_safe(parsed['suburb'] or '')}'")

    params: dict[str, str | int] = {
        "where": " AND ".join(where_clauses),
        "outFields": "COMPLETE_ADDRESS,BUILDING_NAME,NUMBER_FIRST,STREET_NAME,STREET_TYPE,LOCALITY_NAME,STATE,POSTCODE,LONGITUDE,LATITUDE",
        "f": "json",
        "resultRecordCount": max(1, min(limit, 10)),
    }

    timeout = min(settings.http_timeout_seconds, 8.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(settings.national_address_points_url, params=params, headers=headers)
            if resp.status_code != 200:
                return []
            data = resp.json()
    except Exception:
        return []

    results: list[GeocodedLocation] = []
    features = data.get("features", []) if isinstance(data, dict) else []
    for feat in features:
        attrs = feat.get("attributes") or {}
        geom = feat.get("geometry") or {}
        raw_lat = attrs.get("LATITUDE") or geom.get("y")
        raw_lon = attrs.get("LONGITUDE") or geom.get("x")
        if not raw_lat or not raw_lon:
            continue

        st_abbr = str(attrs.get("STATE") or parsed.get("state") or "").upper()
        locality = str(attrs.get("LOCALITY_NAME") or parsed.get("suburb") or "").title()
        pc = str(attrs.get("POSTCODE") or parsed.get("postcode") or "").strip() or None
        num = attrs.get("NUMBER_FIRST") or parsed.get("street_number") or ""
        sname = str(attrs.get("STREET_NAME") or street_name).title()
        stype = str(attrs.get("STREET_TYPE") or parsed.get("street_type") or "").title()

        street_line = " ".join(p for p in (str(num).strip(), sname, stype) if p).strip()
        locality_tail = " ".join(p for p in (locality, st_abbr, pc or "") if p).strip()
        display_name = f"{street_line}, {locality_tail}, Australia".strip(", ")
        bldg = str(attrs.get("BUILDING_NAME") or "").strip() or street_line or None

        results.append(
            GeocodedLocation(
                lat=float(raw_lat),
                lon=float(raw_lon),
                display_name=display_name,
                building_name=bldg,
                postcode=pc,
                state=st_abbr or None,
                city=locality or None,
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
    """Resolve an Australian address against nationwide G-NAF and state cadastral registries."""
    cleaned = query.strip()
    if len(cleaned) < 3:
        return []

    parsed = parse_australian_address(cleaned)
    if state and not parsed.get("state"):
        state_up = state.strip().upper()
        parsed["state"] = FULL_STATE_TO_ABBR.get(state_up, state_up if state_up in AU_STATES else None)
    if city and not parsed.get("suburb"):
        parsed["suburb"] = _sql_safe(city)

    target_state = parsed.get("state")
    is_au = (
        (country_code and country_code.upper() == "AU")
        or "AUSTRALIA" in cleaned.upper()
        or bool(target_state and target_state in AU_STATES)
        or bool(parsed.get("street_name") and parsed.get("street_number"))
    )
    if not is_au:
        return []

    tasks = [query_national_gnaf(parsed, limit=limit)]
    if target_state == "ACT" or (not target_state and parsed.get("street_name")):
        tasks.insert(0, query_act_cadastre(parsed, cleaned, limit=limit))

    batches = await asyncio.gather(*tasks, return_exceptions=True)
    combined: list[GeocodedLocation] = []
    seen: set[tuple[float, float]] = set()
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for loc in batch:
            key = (round(loc.lat, 4), round(loc.lon, 4))
            if key not in seen:
                combined.append(loc)
                seen.add(key)
            if len(combined) >= limit:
                return combined
    return combined
