"""Coordinate reference system helpers (WGS84 <-> local metric UTM)."""

from __future__ import annotations

from dataclasses import dataclass

from pyproj import CRS, Transformer
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform


@dataclass(frozen=True, slots=True)
class LocalMetricFrame:
    """Projects WGS84 lon/lat to local meters centered at (origin_lat, origin_lon)."""

    origin_lat: float
    origin_lon: float
    utm_crs: CRS
    origin_x: float
    origin_y: float
    to_utm: Transformer
    to_wgs84: Transformer

    @classmethod
    def from_lat_lon(cls, lat: float, lon: float) -> LocalMetricFrame:
        """Create a local metric frame using the appropriate UTM zone."""
        zone = int((lon + 180.0) // 6.0) + 1
        epsg = 32600 + zone if lat >= 0.0 else 32700 + zone
        utm_crs = CRS.from_epsg(epsg)
        wgs84 = CRS.from_epsg(4326)
        to_utm = Transformer.from_crs(wgs84, utm_crs, always_xy=True)
        to_wgs84 = Transformer.from_crs(utm_crs, wgs84, always_xy=True)
        origin_x, origin_y = to_utm.transform(lon, lat)
        return cls(
            origin_lat=lat,
            origin_lon=lon,
            utm_crs=utm_crs,
            origin_x=origin_x,
            origin_y=origin_y,
            to_utm=to_utm,
            to_wgs84=to_wgs84,
        )

    def lonlat_to_local(self, lon: float, lat: float) -> tuple[float, float]:
        """Convert WGS84 (lon, lat) to local (east_m, north_m)."""
        x, y = self.to_utm.transform(lon, lat)
        return x - self.origin_x, y - self.origin_y

    def local_to_lonlat(self, east_m: float, north_m: float) -> tuple[float, float]:
        """Convert local (east_m, north_m) to WGS84 (lon, lat)."""
        lon, lat = self.to_wgs84.transform(self.origin_x + east_m, self.origin_y + north_m)
        return float(lon), float(lat)

    def geom_to_local(self, geom: BaseGeometry) -> BaseGeometry:
        """Transform a WGS84 Shapely geometry into local meters."""
        return transform(
            lambda x, y, z=None: self.lonlat_to_local(x, y),
            geom,
        )

    def geom_to_wgs84(self, geom: BaseGeometry) -> BaseGeometry:
        """Transform a local-meter Shapely geometry back to WGS84."""
        return transform(
            lambda x, y, z=None: self.local_to_lonlat(x, y),
            geom,
        )
