import maplibregl from 'maplibre-gl';
import type { QuoteResponseData } from '../types/solar';

/**
 * Heatmap color ramp interpolation expression for MapLibre GL based on solar access.
 */
export const HEATMAP_COLOR_EXPRESSION: maplibregl.ExpressionSpecification = [
  'interpolate',
  ['linear'],
  ['coalesce', ['get', 'solar_access'], 0.62],
  0.56,
  '#ea580c', // Deep orange for lowest solar access (~56%)
  0.61,
  '#f59e0b', // Amber (~61%)
  0.65,
  '#eab308', // Gold (~65%)
  0.68,
  '#84cc16', // Bright lime-green for highest solar access (>68%)
];

/**
 * Computes bounding box enclosing all target buildings, neighbors, and solar panels.
 */
export function collectBounds(data: QuoteResponseData): maplibregl.LngLatBounds | null {
  const bounds = new maplibregl.LngLatBounds();
  let hasPoint = false;

  const walk = (coords: unknown) => {
    if (!Array.isArray(coords) || coords.length === 0) return;
    if (typeof coords[0] === 'number' && typeof coords[1] === 'number') {
      bounds.extend([coords[0], coords[1]]);
      hasPoint = true;
      return;
    }
    for (const item of coords) walk(item);
  };

  for (const f of data.geojson.buildings.features) walk(f.geometry.coordinates);
  for (const f of data.geojson.panels.features) walk(f.geometry.coordinates);
  return hasPoint ? bounds : null;
}
