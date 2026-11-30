import type { GeoJSONFeature, GeoJSONFeatureCollection } from '../types/solar';

const METERS_PER_DEGREE_LAT = 111_320.0;

/**
 * Convert meter offsets to longitude / latitude deltas at a given latitude.
 */
export function metersToDegrees(
  dEastM: number,
  dNorthM: number,
  refLat: number
): { dLng: number; dLat: number } {
  const cosLat = Math.max(0.1, Math.cos((refLat * Math.PI) / 180.0));
  return {
    dLng: dEastM / (METERS_PER_DEGREE_LAT * cosLat),
    dLat: dNorthM / METERS_PER_DEGREE_LAT,
  };
}

/**
 * Convert longitude / latitude deltas to local east / north metric meters at a given latitude.
 */
export function degreesToMeters(
  dLng: number,
  dLat: number,
  refLat: number
): { dEastM: number; dNorthM: number } {
  const cosLat = Math.max(0.1, Math.cos((refLat * Math.PI) / 180.0));
  return {
    dEastM: dLng * METERS_PER_DEGREE_LAT * cosLat,
    dNorthM: dLat * METERS_PER_DEGREE_LAT,
  };
}

/**
 * Recursively offsets GeoJSON coordinates by [dLng, dLat].
 */
export function offsetCoordinates(coords: unknown, dLng: number, dLat: number): unknown {
  if (!Array.isArray(coords)) return coords;
  if (coords.length >= 2 && typeof coords[0] === 'number' && typeof coords[1] === 'number') {
    return [coords[0] + dLng, coords[1] + dLat, ...(coords.slice(2) as number[])];
  }
  return coords.map((sub) => offsetCoordinates(sub, dLng, dLat));
}

/**
 * Offsets a GeoJSON FeatureCollection in-place or returning a cloned collection.
 */
export function translateFeatureCollection(
  fc: GeoJSONFeatureCollection,
  dLng: number,
  dLat: number,
  filter?: (feature: GeoJSONFeature) => boolean
): GeoJSONFeatureCollection {
  if (!fc || !Array.isArray(fc.features)) return fc;

  const translatedFeatures = fc.features.map((feat) => {
    if (filter && !filter(feat)) return feat;
    return {
      ...feat,
      geometry: {
        ...feat.geometry,
        coordinates: offsetCoordinates(feat.geometry.coordinates, dLng, dLat) as never,
      },
    };
  });

  return {
    type: 'FeatureCollection',
    features: translatedFeatures,
  };
}
