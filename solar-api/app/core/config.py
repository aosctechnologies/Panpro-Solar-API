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
    overture_stac_url: str = "https://stac.overturemaps.org/catalog.json"
    overture_buildings_pmtiles_url: str = "https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/2026-11-18.0/buildings.pmtiles"
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    nominatim_url: str = "https://nominatim.openstreetmap.org/search"
    nominatim_reverse_url: str = "https://nominatim.openstreetmap.org/reverse"
    photon_url: str = "https://photon.komoot.io/api"
    act_address_url: str = "https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/ACTGOV_ADDRESSES/FeatureServer/0/query"
    act_buildings_url: str = "https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/ACTGOV_BUILDING_FOOTPRINTS/FeatureServer/0/query"
    act_blocks_url: str = "https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/ACTGOV_BLOCKS/FeatureServer/0/query"
    nsw_parcels_url: str = "https://maps.six.nsw.gov.au/arcgis/rest/services/public/NSW_Cadastre/MapServer/9/query"
    qld_parcels_url: str = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/PlanningCadastre/LandParcelPropertyFramework/MapServer/4/query"
    qld_buildings_url: str = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Structure/BuildingsAndSettlements/MapServer/11/query"
    qld_buildings_topo_url: str = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Structure/BuildingsAndSettlements/MapServer/20/query"
    wa_buildings_url: str = "https://services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Buildings_and_Structures/MapServer/0/query"
    nsw_address_url: str = "https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Geocoded_Addressing_Theme/FeatureServer/1/query"
    qld_address_url: str = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Location/Addressing/MapServer/find"
    national_address_points_url: str = "https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/national_address_points/FeatureServer/0/query"
    open_meteo_weather_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_elevation_url: str = "https://api.open-meteo.com/v1/elevation"
    cdr_eme_base_url: str = "https://cdr.energymadeeasy.gov.au"
    groq_api_key: str | None = None
    hf_api_token: str | None = None
    cdr_register_url: str = "https://api.cdr.gov.au/cdr-register/v1/energy/data-holders/brands/summary"
    wa_synergy_a1_url: str = "https://www.synergy.net.au/Your-home/Energy-plans/Home-Plan-A1"
    wa_synergy_debs_url: str = "https://www.synergy.net.au/Your-home/Manage-account/Solar-connections-and-upgrades/Distributed-Energy-Buyback-Scheme"
    nt_jacana_res_url: str = "https://jacanaenergy.com.au/residential/pricing"
    nt_jacana_bus_url: str = "https://jacanaenergy.com.au/business/pricing"
    tariff_cache_ttl_seconds: int = 21600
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
