"""Address geocoding provider using OpenStreetMap Nominatim."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings

_BUILDING_NAME_KEYS = (
    "name",
    "building",
    "amenity",
    "leisure",
    "shop",
    "office",
    "tourism",
    "college",
    "university",
    "hotel",
)


class GeocodingError(ValueError):
    """Raised when an address cannot be resolved to coordinates."""


@dataclass(frozen=True, slots=True)
class GeocodedLocation:
    """Resolved latitude, longitude, display name, building name, postcode, state, city, country, country_code."""

    lat: float
    lon: float
    display_name: str
    building_name: str | None = None
    postcode: str | None = None
    state: str | None = None
    city: str | None = None
    country: str | None = None
    country_code: str | None = None


def _extract_location_details(
    item: dict[str, Any],
) -> tuple[str | None, str | None, str | None, str | None, str | None, str | None]:
    """Extract (building_name, postcode, state, city, country, country_code) from a Nominatim JSON payload."""
    raw_addr = item.get("address")
    addr: dict[str, Any] = raw_addr if isinstance(raw_addr, dict) else {}

    building_name: str | None = None
    for key in _BUILDING_NAME_KEYS:
        val = item.get(key) or addr.get(key)
        if isinstance(val, str) and val.strip() and val.lower() != "yes":
            building_name = val.strip()
            break

    raw_pc = addr.get("postcode")
    postcode = raw_pc.strip() if isinstance(raw_pc, str) and raw_pc.strip() else None

    raw_state = addr.get("state") or addr.get("ISO3166-2-lvl4") or addr.get("region")
    state = raw_state.strip() if isinstance(raw_state, str) and raw_state.strip() else None

    raw_city = (
        addr.get("city")
        or addr.get("town")
        or addr.get("village")
        or addr.get("municipality")
        or addr.get("suburb")
        or addr.get("city_district")
        or addr.get("county")
    )
    city = raw_city.strip() if isinstance(raw_city, str) and raw_city.strip() else None

    raw_country = addr.get("country")
    country = raw_country.strip() if isinstance(raw_country, str) and raw_country.strip() else None

    raw_cc = addr.get("country_code")
    country_code = raw_cc.strip().upper() if isinstance(raw_cc, str) and raw_cc.strip() else None

    return building_name, postcode, state, city, country, country_code


async def geocode_address(address: str) -> GeocodedLocation:
    """Resolve a street/home address to (lat, lon) via Australian cadastre or Nominatim with progressive fallback."""
    cleaned = address.strip()
    if len(cleaned) < 3:
        raise GeocodingError("Address must be at least 3 characters long.")

    # 0. Tier 1: Authoritative Australian Cadastre & G-NAF registry lookup
    try:
        from app.providers.australian_address_provider import lookup_australian_cadastre
        au_matches = await lookup_australian_cadastre(cleaned, limit=1)
        if au_matches:
            return au_matches[0]
    except Exception:
        pass

    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}

    # Build progressively broader queries when house/lane numbers aren't in OSM
    candidates: list[str] = [cleaned]
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    for idx in range(1, len(parts)):
        broader = ", ".join(parts[idx:])
        if len(broader) >= 3 and broader not in candidates:
            candidates.append(broader)

    # Also progressively drop leading tokens (house/lane/colony names) when commas are sparse
    tokens = cleaned.replace(",", " ").split()
    if len(tokens) > 2:
        for skip in range(1, min(len(tokens) - 1, 15)):
            tail = " ".join(tokens[skip:])
            if tail not in candidates:
                candidates.append(tail)

    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        for query in candidates:
            resp = await client.get(
                settings.nominatim_url,
                params={"q": query, "format": "jsonv2", "addressdetails": 1, "limit": 1},
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                results = data
                break

    if not results:
        raise GeocodingError(f"Could not geocode address: '{cleaned}'.")

    top = results[0]
    bldg_name, postcode, state, city, country, country_code = _extract_location_details(top)

    return GeocodedLocation(
        lat=float(str(top["lat"])),
        lon=float(str(top["lon"])),
        display_name=str(top.get("display_name", cleaned)),
        building_name=bldg_name,
        postcode=postcode,
        state=state,
        city=city,
        country=country,
        country_code=country_code,
    )


async def reverse_geocode(lat: float, lon: float) -> GeocodedLocation:
    """Reverse geocode (lat, lon) via Nominatim to retrieve address, building name, and postcode."""
    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    params: dict[str, str | float] = {
        "lat": lat,
        "lon": lon,
        "format": "jsonv2",
        "addressdetails": 1,
    }
    try:
        async with httpx.AsyncClient(timeout=min(settings.http_timeout_seconds, 8.0)) as client:
            resp = await client.get(settings.nominatim_reverse_url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        # Fallback if Nominatim reverse is down or rate-limited
        return GeocodedLocation(
            lat=lat,
            lon=lon,
            display_name=f"{lat:.5f}, {lon:.5f}",
        )

    display_name = str(data.get("display_name", f"{lat:.5f}, {lon:.5f}"))
    payload = data if isinstance(data, dict) else {}
    bldg_name, postcode, state, city, country, country_code = _extract_location_details(payload)

    return GeocodedLocation(
        lat=lat,
        lon=lon,
        display_name=display_name,
        building_name=bldg_name,
        postcode=postcode,
        state=state,
        city=city,
        country=country,
        country_code=country_code,
    )


async def resolve_au_postcode(state: str, city: str | None = None) -> str | None:
    """Resolve an Australian state + optional city/suburb/region to a 4-digit postcode."""
    parts = [p.strip() for p in (city, state, "Australia") if p and p.strip()]
    if len(parts) < 2:
        return None
    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    params: dict[str, str | int] = {
        "q": ", ".join(parts),
        "format": "jsonv2",
        "addressdetails": 1,
        "countrycodes": "au",
        "limit": 3,
    }
    try:
        async with httpx.AsyncClient(timeout=min(settings.http_timeout_seconds, 6.0)) as client:
            resp = await client.get(settings.nominatim_url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return None

    if not isinstance(data, list):
        return None
    for item in data:
        if isinstance(item, dict):
            details = _extract_location_details(item)
            postcode = details[1]
            if postcode and postcode.isdigit() and len(postcode) == 4:
                return postcode
    return None


def _build_candidate_queries(
    query: str,
    city: str | None = None,
    state: str | None = None,
) -> list[str]:
    """Generate progressively broader candidate queries to find real addresses/streets/POIs."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    context_parts = [cleaned]
    if city and city.strip() and city.strip().lower() not in cleaned.lower():
        context_parts.append(city.strip())
    if state and state.strip() and state.strip().lower() not in cleaned.lower():
        context_parts.append(state.strip())
    full_q = ", ".join(context_parts)

    candidates: list[str] = [full_q]
    if full_q != cleaned:
        candidates.append(cleaned)

    no_commas = " ".join(p.strip() for p in cleaned.split(",") if p.strip())
    if no_commas not in candidates:
        candidates.append(no_commas)

    ctx_no_commas = " ".join(p.strip() for p in context_parts if p.strip())
    if ctx_no_commas not in candidates:
        candidates.append(ctx_no_commas)

    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    if len(parts) > 1:
        for idx in range(1, len(parts)):
            sub = ", ".join(parts[idx:])
            if sub not in candidates:
                candidates.append(sub)
            sub_nc = " ".join(parts[idx:])
            if sub_nc not in candidates:
                candidates.append(sub_nc)
        if len(parts) > 2:
            first_last = f"{parts[0]} {parts[-1]}"
            if first_last not in candidates:
                candidates.append(first_last)

    tokens = no_commas.split()
    if len(tokens) > 2:
        for skip in range(1, min(len(tokens) - 1, 5)):
            tail = " ".join(tokens[skip:])
            if tail not in candidates and len(tail) >= 3:
                candidates.append(tail)

    return candidates


async def _query_photon(
    candidates: list[str],
    country_code: str | None = None,
    limit: int = 5,
) -> list[GeocodedLocation]:
    """Query Photon elasticsearch geocoder with candidates and optional country bias."""
    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    timeout = min(settings.http_timeout_seconds, 5.0)

    results: list[GeocodedLocation] = []
    seen_coords: set[tuple[float, float]] = set()

    async with httpx.AsyncClient(timeout=timeout) as client:
        for q in candidates[:4]:
            params: dict[str, str | int] = {"q": q, "limit": max(limit * 2, 6)}
            if country_code and len(country_code.strip()) == 2:
                params["countrycode"] = country_code.strip().lower()

            try:
                resp = await client.get(settings.photon_url, params=params, headers=headers)
                if resp.status_code != 200:
                    continue
                data = resp.json()
            except Exception:
                continue

            features = data.get("features", []) if isinstance(data, dict) else []
            for feat in features:
                if not isinstance(feat, dict):
                    continue
                geom = feat.get("geometry", {})
                coords = geom.get("coordinates", [])
                if not isinstance(coords, list) or len(coords) < 2:
                    continue
                lon, lat = float(coords[0]), float(coords[1])
                rounded = (round(lat, 4), round(lon, 4))
                if rounded in seen_coords:
                    continue

                props = feat.get("properties", {})
                if not isinstance(props, dict):
                    continue

                name = str(props.get("name", "")).strip() or None
                housenumber = str(props.get("housenumber", "")).strip() or None
                street = str(props.get("street", "")).strip() or None
                city = (
                    str(
                        props.get("city")
                        or props.get("town")
                        or props.get("village")
                        or props.get("district")
                        or props.get("county")
                        or ""
                    ).strip()
                    or None
                )
                state = str(props.get("state", "")).strip() or None
                country = str(props.get("country", "")).strip() or None
                postcode = str(props.get("postcode", "")).strip() or None
                cc = str(props.get("countrycode", "")).strip().upper() or None

                parts: list[str] = []
                if name:
                    parts.append(name)
                street_line = " ".join(filter(None, [housenumber, street])).strip()
                if street_line and (not name or street_line.lower() not in name.lower()):
                    parts.append(street_line)
                if city and (not name or city.lower() not in name.lower()):
                    parts.append(city)
                if state and (not name or state.lower() not in name.lower()):
                    parts.append(state)
                if postcode:
                    parts.append(postcode)
                if country and (not name or country.lower() not in name.lower()):
                    parts.append(country)

                display_name = ", ".join(parts) if parts else q
                bldg = name if (street or city) and name else None

                results.append(
                    GeocodedLocation(
                        lat=lat,
                        lon=lon,
                        display_name=display_name,
                        building_name=bldg,
                        postcode=postcode,
                        state=state,
                        city=city,
                        country=country,
                        country_code=cc,
                    )
                )
                seen_coords.add(rounded)
                if len(results) >= limit:
                    return results

            if len(results) >= max(2, limit):
                break

    return results


async def _query_nominatim_autocomplete(
    candidates: list[str],
    country_code: str | None = None,
    limit: int = 5,
    existing_coords: set[tuple[float, float]] | None = None,
) -> list[GeocodedLocation]:
    """Query OSM Nominatim for autocomplete suggestions with candidate fallback."""
    settings = get_settings()
    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    timeout = min(settings.http_timeout_seconds, 5.0)

    results: list[GeocodedLocation] = []
    seen = set(existing_coords) if existing_coords else set()

    async with httpx.AsyncClient(timeout=timeout) as client:
        for q in candidates[:3]:
            params: dict[str, str | int] = {
                "q": q,
                "format": "jsonv2",
                "addressdetails": 1,
                "limit": limit,
            }
            if country_code and len(country_code.strip()) == 2:
                params["countrycodes"] = country_code.strip().lower()

            try:
                resp = await client.get(settings.nominatim_url, params=params, headers=headers)
                if resp.status_code != 200:
                    continue
                data = resp.json()
            except Exception:
                continue

            if not isinstance(data, list):
                continue

            for item in data:
                if not isinstance(item, dict) or "lat" not in item or "lon" not in item:
                    continue
                lat, lon = float(str(item["lat"])), float(str(item["lon"]))
                rounded = (round(lat, 4), round(lon, 4))
                if rounded in seen:
                    continue

                bldg_name, postcode, state, city, country, cc = _extract_location_details(item)
                disp = str(item.get("display_name", q))
                results.append(
                    GeocodedLocation(
                        lat=lat,
                        lon=lon,
                        display_name=disp,
                        building_name=bldg_name,
                        postcode=postcode,
                        state=state,
                        city=city,
                        country=country,
                        country_code=cc,
                    )
                )
                seen.add(rounded)
                if len(results) >= limit:
                    return results

            if len(results) >= max(1, limit):
                break

    return results


async def autocomplete_address(
    query: str,
    country_code: str | None = None,
    state: str | None = None,
    city: str | None = None,
    limit: int = 5,
) -> list[GeocodedLocation]:
    """Return address autocomplete suggestions globally or filtered by country/state/city."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    target_limit = max(1, min(limit, 10))
    results: list[GeocodedLocation] = []
    seen: set[tuple[float, float]] = set()

    # Tier 1: Australian Cadastre & G-NAF (if Australian query)
    try:
        from app.providers.australian_address_provider import lookup_australian_cadastre
        au_matches = await lookup_australian_cadastre(
            cleaned,
            country_code=country_code,
            state=state,
            city=city,
            limit=target_limit,
        )
        for am in au_matches:
            rounded = (round(am.lat, 4), round(am.lon, 4))
            if rounded not in seen:
                results.append(am)
                seen.add(rounded)
    except Exception:
        pass

    # If Australian cadastre already satisfied the request or provides candidates, supplement via Photon
    remaining_limit = target_limit - len(results)
    if remaining_limit > 0:
        candidates = _build_candidate_queries(cleaned, city=city, state=state)

        # Tier 2: Photon elastic geocoder (fast, typo-tolerant, global POIs and streets)
        photon_results = await _query_photon(candidates, country_code=country_code, limit=remaining_limit)
        for pr in photon_results:
            rounded = (round(pr.lat, 4), round(pr.lon, 4))
            if rounded not in seen:
                results.append(pr)
                seen.add(rounded)

        # Tier 3: Nominatim fallback / supplement if still under limit
        if len(results) < target_limit:
            nom_results = await _query_nominatim_autocomplete(
                candidates,
                country_code=country_code,
                limit=target_limit - len(results),
                existing_coords=seen,
            )
            for nr in nom_results:
                rounded = (round(nr.lat, 4), round(nr.lon, 4))
                if rounded not in seen:
                    results.append(nr)
                    seen.add(rounded)

    # Optional regional filtering if state/city is specified (soft preference without wiping results)
    if state or city:
        city_l = city.strip().lower() if city and city.strip() else None
        state_l = state.strip().lower() if state and state.strip() else None

        matched: list[GeocodedLocation] = []
        unmatched: list[GeocodedLocation] = []
        for r in results:
            disp_l = r.display_name.lower()
            r_city_l = (r.city or "").lower()
            r_state_l = (r.state or "").lower()

            matches_city = not city_l or city_l in disp_l or city_l in r_city_l
            matches_state = not state_l or state_l in disp_l or state_l in r_state_l

            if matches_city and matches_state:
                matched.append(r)
            else:
                unmatched.append(r)

        if matched:
            results = matched + unmatched

    return results[:target_limit]
