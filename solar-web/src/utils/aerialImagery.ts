/**
 * Australian Government aerial imagery providers and OpenFreeMap street label definitions.
 */

export interface AerialImageryConfig {
  sourceId: string;
  attribution: string;
  tiles: string[];
  tileSize: number;
  maxzoom: number;
  providerName: string;
}

/**
 * Determine the optimal high-resolution government aerial imagery source
 * based on geographic coordinates (ACT, NSW, QLD, with Esri fallback).
 */
export function getAerialImageryConfig(lat: number, lon: number): AerialImageryConfig {
  // 1. Australian Capital Territory (ACT) — ACTmapi 75mm Urban Orthophoto
  if (lat >= -35.95 && lat <= -35.10 && lon >= 148.75 && lon <= 149.45) {
    return {
      sourceId: 'actmapi-aerial',
      providerName: 'ACTmapi (ACT Government 75mm Aerial)',
      attribution: '&copy; ACT Government (ACTmapi)',
      tiles: [
        'https://data4.actmapi.act.gov.au/arcgis/rest/services/ACT_IMAGERY_MGA2020/2023_09_urban_75mm/ImageServer/exportImage?bbox={bbox-epsg-3857}&bboxSR=3857&imageSR=3857&size=256,256&f=image',
      ],
      tileSize: 256,
      maxzoom: 21,
    };
  }

  // 2. New South Wales (NSW) — NSW Spatial Services SIX Maps
  if (lat >= -37.55 && lat <= -28.15 && lon >= 140.95 && lon <= 153.65) {
    return {
      sourceId: 'nsw-six-aerial',
      providerName: 'NSW Spatial Services (SIX Maps)',
      attribution: '&copy; State of New South Wales (Spatial Services)',
      tiles: [
        'https://maps.six.nsw.gov.au/arcgis/rest/services/public/NSW_Imagery/MapServer/tile/{z}/{y}/{x}',
      ],
      tileSize: 256,
      maxzoom: 21,
    };
  }

  // 3. Queensland (QLD) — QLD Spatial Latest State Imagery Program
  if (lat >= -29.20 && lat <= -9.10 && lon >= 137.95 && lon <= 153.60) {
    return {
      sourceId: 'qld-spatial-aerial',
      providerName: 'QLD Spatial (Queensland Government)',
      attribution: '&copy; State of Queensland (QLD Spatial)',
      tiles: [
        'https://spatial-img.information.qld.gov.au/arcgis/rest/services/Basemaps/LatestStateProgram_AllUsers/ImageServer/exportImage?bbox={bbox-epsg-3857}&bboxSR=3857&imageSR=3857&size=256,256&f=image',
      ],
      tileSize: 256,
      maxzoom: 21,
    };
  }

  // 4. Default / Global Fallback — Esri World Imagery
  return {
    sourceId: 'esri-satellite-fallback',
    providerName: 'Esri World Imagery',
    attribution: '&copy; Esri World Imagery',
    tiles: [
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    ],
    tileSize: 256,
    maxzoom: 20,
  };
}

export const OPENFREEMAP_LABELS_CONFIG = {
  sourceId: 'openfreemap-vector',
  roadLayerId: 'openfreemap-road-labels',
  placeLayerId: 'openfreemap-place-labels',
  tileJsonUrl: 'https://tiles.openfreemap.org/planet',
  glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  font: ['Noto Sans Regular'] as string[],
};
