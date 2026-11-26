"""Application configuration externalized via environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Panpro Solar API"
    app_env: str = "development"
    log_level: str = "INFO"
    upload_dir: Path = Path("./data/uploads")
    max_upload_mb: int = 100

    # Allowlisted external endpoints
    openfreemap_tilejson_url: str = "https://tiles.openfreemap.org/planet"
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    nominatim_url: str = "https://nominatim.openstreetmap.org/search"
    nominatim_reverse_url: str = "https://nominatim.openstreetmap.org/reverse"
    open_meteo_weather_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_elevation_url: str = "https://api.open-meteo.com/v1/elevation"
    http_timeout_seconds: float = 15.0

    # Default PV & geometry parameters
    default_panel_width_m: float = 1.134
    default_panel_height_m: float = 1.722
    default_panel_watts: int = 430
    default_setback_m: float = 0.5
    default_min_solar_access: float = 0.70
    default_system_losses: float = 0.14
    default_grid_resolution_m: float = 0.5


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton settings instance."""
    return Settings()
