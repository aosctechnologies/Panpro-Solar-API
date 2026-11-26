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
    """Resolved latitude, longitude, display name, building name, postcode, and state."""

    lat: float
    lon: float
    display_name: str
    building_name: str | None = None
    postcode: str | None = None
    state: str | None = None


def _extract_location_details(
    item: dict[str, Any],
) -> tuple[str | None, str | None, str | None]:
    """Extract (building_name, postcode, state) from a Nominatim JSON payload."""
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

    raw_state = addr.get("state") or addr.get("ISO3166-2-lvl4")
    state = raw_state.strip() if isinstance(raw_state, str) and raw_state.strip() else None
    return building_name, postcode, state


async def geocode_address(address: str) -> GeocodedLocation:
    """Resolve a street/home address to (lat, lon) via Nominatim with progressive fallback."""
    cleaned = address.strip()
    if len(cleaned) < 3:
        raise GeocodingError("Address must be at least 3 characters long.")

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
    bldg_name, postcode, state = _extract_location_details(top)

    return GeocodedLocation(
        lat=float(str(top["lat"])),
        lon=float(str(top["lon"])),
        display_name=str(top.get("display_name", cleaned)),
        building_name=bldg_name,
        postcode=postcode,
        state=state,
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
    building_name, postcode, state = _extract_location_details(payload)

    return GeocodedLocation(
        lat=lat,
        lon=lon,
        display_name=display_name,
        building_name=building_name,
        postcode=postcode,
        state=state,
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
            _, postcode, _ = _extract_location_details(item)
            if postcode and postcode.isdigit() and len(postcode) == 4:
                return postcode
    return None


async def autocomplete_address(
    query: str,
    country_code: str | None = None,
    state: str | None = None,
    city: str | None = None,
    limit: int = 5,
) -> list[GeocodedLocation]:
    """Return address autocomplete suggestions strictly filtered by country/state/city."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    context_parts = [cleaned]
    if city and city.strip() and city.strip().lower() not in cleaned.lower():
        context_parts.append(city.strip())
    if state and state.strip() and state.strip().lower() not in cleaned.lower():
        context_parts.append(state.strip())
    full_q = ", ".join(context_parts)

    settings = get_settings()
    params: dict[str, str | int] = {
        "q": full_q,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": 15,
    }
    if country_code and len(country_code.strip()) == 2:
        params["countrycodes"] = country_code.strip().lower()

    headers = {"User-Agent": "solar-api/0.1.0 (solar-analysis-service)"}
    try:
        async with httpx.AsyncClient(timeout=min(settings.http_timeout_seconds, 6.0)) as client:
            resp = await client.get(settings.nominatim_url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return []

    if not isinstance(data, list):
        return []

    city_l = city.strip().lower() if city and city.strip() else None
    state_l = state.strip().lower() if state and state.strip() else None

    filtered: list[GeocodedLocation] = []
    for item in data:
        if "lat" not in item or "lon" not in item:
            continue
        disp = str(item.get("display_name", cleaned))
        disp_l = disp.lower()
        addr = item.get("address") if isinstance(item.get("address"), dict) else {}
        addr_text = " ".join(str(v).lower() for v in addr.values())

        if state_l and state_l not in disp_l and state_l not in addr_text:
            continue
        if city_l and city_l not in disp_l and city_l not in addr_text:
            continue

        bldg_name, postcode, res_state = _extract_location_details(item)
        filtered.append(
            GeocodedLocation(
                lat=float(str(item["lat"])),
                lon=float(str(item["lon"])),
                display_name=disp,
                building_name=bldg_name,
                postcode=postcode,
                state=res_state,
            )
        )
        if len(filtered) >= max(1, min(limit, 10)):
            break

    return filtered
