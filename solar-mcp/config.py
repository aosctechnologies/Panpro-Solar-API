"""Configuration settings for Panpro Solar MCP Server."""

from __future__ import annotations

import os
from pydantic import BaseModel


class Settings(BaseModel):
    """Runtime configuration settings."""

    server_name: str = "panpro-solar-mcp"
    server_version: str = "1.0.0"
    solar_api_base_url: str = os.getenv("SOLAR_API_BASE_URL", "http://127.0.0.1:8000")
    default_currency: str = os.getenv("DEFAULT_CURRENCY", "AUD")
    default_radius_m: float = float(os.getenv("DEFAULT_RADIUS_M", "60.0"))
    request_timeout_seconds: float = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "30.0"))


settings = Settings()
