"""Panpro Solar Model Context Protocol (MCP) Server.

Provides tools for AI assistants to perform 3D solar CAD layout analysis,
DSM digital surface model void detection, roof facet orientation, and
25-year financial quotations.
"""

from __future__ import annotations

import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

from config import settings
from tools.cad_tools import analyze_solar_potential
from tools.geocoding_tools import geocode_location, search_address
from tools.quotation_tools import calculate_solar_quotation

# Initialize the FastMCP Server
mcp = FastMCP(
    name=settings.server_name,
    dependencies=["httpx", "pydantic"],
)

# ---------------------------------------------------------------------------
# MCP Tool Registrations
# ---------------------------------------------------------------------------


@mcp.tool()
async def tool_search_address(query: str, limit: int = 5) -> dict:
    """Search building addresses and return autocomplete candidates.

    Args:
        query: Full or partial street address.
        limit: Maximum results (1-10).
    """
    return await search_address(query=query, limit=limit)


@mcp.tool()
async def tool_geocode_location(address: str) -> dict:
    """Resolve an address to precise latitude, longitude, and building metadata.

    Args:
        address: Target street address or landmark.
    """
    return await geocode_location(address=address)


@mcp.tool()
async def tool_analyze_solar_potential(
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    radius_m: float = 60.0,
    dsm_id: str | None = None,
) -> dict:
    """Perform 3D solar CAD roof reconstruction and PV panel layout analysis.

    Calculates building footprints, DSM roof planes (tilt & azimuth),
    shadow horizon simulation, and optimal panel placement.

    Args:
        address: Street address (if coordinates not provided).
        lat: Latitude in decimal degrees.
        lon: Longitude in decimal degrees.
        radius_m: Surrounding context radius in meters.
        dsm_id: Optional ID of pre-uploaded GeoTIFF DSM.
    """
    return await analyze_solar_potential(
        address=address,
        lat=lat,
        lon=lon,
        radius_m=radius_m,
        dsm_id=dsm_id,
    )


@mcp.tool()
async def tool_calculate_solar_quotation(
    system_capacity_kw: float,
    panel_count: int,
    annual_energy_kwh: float,
    currency: str = "AUD",
    electricity_rate: float = 0.28,
    feed_in_tariff: float = 0.07,
    battery_kwh: float = 0.0,
) -> dict:
    """Generate a formal 25-year financial ROI quotation and Bill of Materials.

    Computes capital expenditure, inverter sizing, payback period, LCOE,
    and environmental carbon offset.

    Args:
        system_capacity_kw: Total peak DC system capacity in kW.
        panel_count: Total solar modules.
        annual_energy_kwh: Expected annual generation in kWh.
        currency: 3-letter currency code (default: AUD).
        electricity_rate: Retail tariff per kWh in local currency.
        feed_in_tariff: Export feed-in tariff per kWh in local currency.
        battery_kwh: Optional battery energy storage capacity in kWh.
    """
    return await calculate_solar_quotation(
        system_capacity_kw=system_capacity_kw,
        panel_count=panel_count,
        annual_energy_kwh=annual_energy_kwh,
        currency=currency,
        electricity_rate=electricity_rate,
        feed_in_tariff=feed_in_tariff,
        battery_kwh=battery_kwh,
    )


@mcp.tool()
async def tool_system_health() -> dict:
    """Report health and operational status of the Panpro Solar MCP service."""
    return {
        "status": "healthy",
        "service": settings.server_name,
        "version": settings.server_version,
        "solar_api_target": settings.solar_api_base_url,
    }


# ---------------------------------------------------------------------------
# HTTP & SSE Remote Transport Application (FastAPI + Mangum)
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Panpro Solar MCP Server",
    description="Remote Model Context Protocol (MCP) server for Panpro Solar CAD & Quotation API",
    version=settings.server_version,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ToolCallRequest(BaseModel):
    name: str
    arguments: dict[str, Any] = {}


@app.get("/")
async def root_index() -> dict:
    """Welcome and discovery endpoint for the MCP server."""
    return {
        "service": settings.server_name,
        "version": settings.server_version,
        "status": "online",
        "description": "Panpro Solar Model Context Protocol (MCP) Server is active and operational.",
        "endpoints": {
            "health": "/health",
            "info": "/info",
            "docs": "/docs",
            "mcp_call": "/mcp/call",
        },
        "available_tools": [
            "search_address",
            "geocode_location",
            "analyze_solar_potential",
            "calculate_solar_quotation",
            "system_health",
        ],
    }


@app.get("/health")
async def health_check() -> dict:
    """Standard container and load-balancer health check endpoint."""
    return {
        "status": "healthy",
        "service": settings.server_name,
        "version": settings.server_version,
    }


@app.get("/info")
async def server_info() -> dict:
    """Expose MCP server metadata and registered tool list."""
    return {
        "server": settings.server_name,
        "version": settings.server_version,
        "protocol": "mcp-2024-11-05",
        "tools": [
            "search_address",
            "geocode_location",
            "analyze_solar_potential",
            "calculate_solar_quotation",
            "system_health",
        ],
    }


@app.post("/mcp/call")
async def execute_tool_call(req: ToolCallRequest) -> dict:
    """HTTP endpoint to execute MCP tools directly."""
    tool_map = {
        "search_address": tool_search_address,
        "geocode_location": tool_geocode_location,
        "analyze_solar_potential": tool_analyze_solar_potential,
        "calculate_solar_quotation": tool_calculate_solar_quotation,
        "system_health": tool_system_health,
    }

    func = tool_map.get(req.name)
    if not func:
        raise HTTPException(
            status_code=404,
            detail=f"Tool '{req.name}' not found. Available tools: {list(tool_map.keys())}",
        )

    try:
        result = await func(**req.arguments)
        return {"tool": req.name, "result": result}
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Execution error in tool '{req.name}': {exc!s}",
        )


# AWS Lambda ASGI handler
handler = Mangum(app, lifespan="off")

if __name__ == "__main__":
    if "--stdio" in sys.argv:
        # Run in Stdio mode for local MCP clients
        mcp.run(transport="stdio")
    else:
        # Run in HTTP mode for web/cloud hosting
        import uvicorn

        uvicorn.run("server:app", host="0.0.0.0", port=8080, reload=False)
