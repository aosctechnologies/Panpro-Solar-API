"""Open-Meteo weather and terrain horizon provider."""

from __future__ import annotations

import math
from dataclasses import dataclass

import httpx
import numpy as np
from numpy.typing import NDArray

from app.core.config import get_settings

DEG_TO_RAD = math.pi / 180.0
RAD_TO_DEG = 180.0 / math.pi
EARTH_RADIUS_M = 6_371_000.0


@dataclass(frozen=True, slots=True)
class HorizonProfile:
    """Azimuth-binned maximum terrain elevation angle (degrees)."""

    step_deg: float
    angles_deg: NDArray[np.float64]

    def altitude_at(self, azimuth_deg: float) -> float:
        """Return interpolated terrain horizon angle (deg) for a given azimuth."""
        if len(self.angles_deg) == 0:
            return 0.0
        az = azimuth_deg % 360.0
        idx_f = az / self.step_deg
        i0 = int(math.floor(idx_f)) % len(self.angles_deg)
        i1 = (i0 + 1) % len(self.angles_deg)
        frac = idx_f - math.floor(idx_f)
        return float(self.angles_deg[i0] * (1.0 - frac) + self.angles_deg[i1] * frac)


async def fetch_average_cloud_cover(lat: float, lon: float) -> float:
    """Fetch 7-day forecast effective cloud cover (%) from Open-Meteo."""
    settings = get_settings()
    params: dict[str, str | float | int] = {
        "latitude": round(lat, 5),
        "longitude": round(lon, 5),
        "hourly": "cloud_cover_low,cloud_cover_mid,cloud_cover_high",
        "forecast_days": 7,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
            resp = await client.get(settings.open_meteo_weather_url, params=params)
            resp.raise_for_status()
            data = resp.json()
        hourly = data.get("hourly", {})
        low = np.array(hourly.get("cloud_cover_low", []), dtype=np.float64)
        mid = np.array(hourly.get("cloud_cover_mid", []), dtype=np.float64)
        high = np.array(hourly.get("cloud_cover_high", []), dtype=np.float64)
        if len(low) == 0:
            return 35.0
        # Effective cover formula matching Helios (low + 0.6*mid + 0.2*high, clamped 0..100)
        eff = np.clip(low + 0.6 * mid + 0.2 * high, 0.0, 100.0)
        return float(np.nanmean(eff))
    except Exception:
        return 35.0


async def fetch_terrain_horizon(
    lat: float,
    lon: float,
    step_deg: float = 15.0,
) -> HorizonProfile:
    """Sample far-field terrain elevation (0.5km..15km) via Open-Meteo elevation API."""
    settings = get_settings()
    n_az = int(round(360.0 / step_deg))
    distances_m = [500.0, 1500.0, 4000.0, 10000.0, 18000.0]

    sample_lats: list[float] = [lat]
    sample_lons: list[float] = [lon]
    cos_lat = max(0.1, math.cos(lat * DEG_TO_RAD))

    for az_idx in range(n_az):
        az_rad = (az_idx * step_deg) * DEG_TO_RAD
        for d_m in distances_m:
            d_lat = (d_m * math.cos(az_rad)) / 111_320.0
            d_lon = (d_m * math.sin(az_rad)) / (111_320.0 * cos_lat)
            sample_lats.append(lat + d_lat)
            sample_lons.append(lon + d_lon)

    angles = np.zeros(n_az, dtype=np.float64)
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
            resp = await client.get(
                settings.open_meteo_elevation_url,
                params={
                    "latitude": ",".join(f"{x:.5f}" for x in sample_lats),
                    "longitude": ",".join(f"{y:.5f}" for y in sample_lons),
                },
            )
            resp.raise_for_status()
            elevations = resp.json().get("elevation", [])
        if len(elevations) != len(sample_lats):
            return HorizonProfile(step_deg=step_deg, angles_deg=angles)

        home_elev = float(elevations[0])
        cursor = 1
        for az_idx in range(n_az):
            max_ang = 0.0
            for d_m in distances_m:
                elev = float(elevations[cursor])
                cursor += 1
                # Earth curvature correction
                drop_m = (d_m * d_m) / (2.0 * EARTH_RADIUS_M)
                dz = (elev - home_elev) - drop_m
                ang = math.atan2(dz, d_m) * RAD_TO_DEG
                if ang > max_ang:
                    max_ang = ang
            angles[az_idx] = max_ang
    except Exception:
        pass

    return HorizonProfile(step_deg=step_deg, angles_deg=angles)
