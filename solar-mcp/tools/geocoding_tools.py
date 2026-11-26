"""Geocoding and address resolution tools for MCP server."""

from __future__ import annotations

import httpx
from config import settings


async def search_address(query: str, limit: int = 5) -> dict:
    """Search for address candidates and return autocomplete suggestions.

    Args:
        query: Full or partial address text to search.
        limit: Maximum number of address suggestions to return (1-10).
    """
    if not query.strip():
        return {"error": "Address query cannot be empty"}

    url = f"{settings.solar_api_base_url}/v1/solar/address-autocomplete"
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.get(url, params={"q": query, "limit": min(max(1, limit), 10)})
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "query": query,
                    "suggestions": data.get("data", []),
                }
            return {
                "error": f"Geocoding service returned status {resp.status_code}",
                "details": resp.text,
            }
    except Exception as exc:
        return {"error": f"Failed to connect to solar API geocoder: {exc!s}"}


async def geocode_location(address: str) -> dict:
    """Geocode a single address string to latitude, longitude, and formatted name.

    Args:
        address: The physical street address or landmark to geocode.
    """
    results = await search_address(address, limit=1)
    if "error" in results:
        return results

    suggestions = results.get("suggestions", [])
    if not suggestions:
        return {"error": f"No coordinates found for address '{address}'"}

    top = suggestions[0]
    return {
        "address": top.get("display_name"),
        "lat": top.get("lat"),
        "lon": top.get("lon"),
        "building_name": top.get("building_name"),
    }
