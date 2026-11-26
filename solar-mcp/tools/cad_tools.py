"""3D CAD roof analysis and solar irradiance tools for MCP server."""

from __future__ import annotations

import httpx
from config import settings


async def analyze_solar_potential(
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    radius_m: float = 60.0,
    dsm_id: str | None = None,
) -> dict:
    """Run comprehensive solar potential, 3D roof plane orientation, and PV placement analysis.

    Ingests building footprints, Digital Surface Model (DSM) elevations, sun paths,
    and terrain horizon shading to calculate usable roof area and optimal solar panel count.

    Args:
        address: Target building address (if lat/lon not provided).
        lat: Latitude in decimal degrees (e.g., -33.8688).
        lon: Longitude in decimal degrees (e.g., 151.2093).
        radius_m: Search radius in meters for surrounding neighbor structures.
        dsm_id: Optional ID of a pre-uploaded GeoTIFF DSM.
    """
    if not address and (lat is None or lon is None):
        return {"error": "Must provide either 'address' or both 'lat' and 'lon'"}

    url = f"{settings.solar_api_base_url}/v1/solar/analyze"
    payload: dict = {
        "radius_m": radius_m,
    }
    if address:
        payload["address"] = address
    if lat is not None and lon is not None:
        payload["lat"] = lat
        payload["lon"] = lon
    if dsm_id:
        payload["dsm_id"] = dsm_id

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                body = resp.json()
                data = body.get("data", {})
                placement = data.get("placement", {})
                return {
                    "success": True,
                    "target_address": data.get("resolved_address") or address,
                    "coordinates": {"lat": data.get("lat"), "lon": data.get("lon")},
                    "total_panels": placement.get("total_panels", 0),
                    "system_capacity_kw": placement.get("system_capacity_kw", 0.0),
                    "annual_energy_kwh": placement.get("annual_energy_kwh", 0.0),
                    "roof_facets_detected": len(data.get("roof_facets", [])),
                    "average_cloud_cover": data.get("cloud_cover_percent"),
                    "details": {
                        "building_height_m": data.get("height_analysis", {}).get("estimated_height_m"),
                        "usable_facets": len(data.get("usable_facets", [])),
                    },
                }
            return {
                "error": f"Solar analysis failed with status {resp.status_code}",
                "details": resp.text,
            }
    except Exception as exc:
        return {"error": f"Failed to execute solar analysis: {exc!s}"}
