import React, { useEffect, useMemo, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { QuoteResponseData } from '../types/solar';
import { Map2DToolbar, type LayerKey } from './Map2DToolbar';
import { getAerialImageryConfig, OPENFREEMAP_LABELS_CONFIG } from '../utils/aerialImagery';

interface Map2DViewerProps {
  data: QuoteResponseData;
  height?: number | string;
  selectedPanelId?: string | null;
  onSelectPanel?: (panelId: string | null) => void;
  onAddExclusion?: (polygon: [number, number][]) => void;
  exclusions?: [number, number][][];
  onClearExclusions?: () => void;
}

function collectBounds(data: QuoteResponseData): maplibregl.LngLatBounds | null {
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

export const Map2DViewer: React.FC<Map2DViewerProps> = ({
  data,
  height = 460,
  selectedPanelId: _selectedPanelId,
  onSelectPanel,
  onAddExclusion,
  exclusions = [],
  onClearExclusions,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [drawingKeepOut, setDrawingKeepOut] = useState(false);
  const [keepOutPts, setKeepOutPts] = useState<[number, number][]>([]);
  const drawingRef = useRef(false);
  drawingRef.current = drawingKeepOut;

  const [visible, setVisible] = useState<Record<LayerKey, boolean>>({
    buildings: true,
    trees: true,
    roof_facets: true,
    usable_area: true,
    panels: true,
  });

  const [colorMode, setColorMode] = useState<'heatmap' | 'uniform'>('heatmap');
  const [pitch3D, setPitch3D] = useState(true);
  const [hoveredInfo, setHoveredInfo] = useState<Record<string, unknown> | null>(null);
  const [selectedInfo, setSelectedInfo] = useState<Record<string, unknown> | null>(null);

  const imageryConfig = useMemo(
    () => getAerialImageryConfig(data.location.lat, data.location.lon),
    [data.location.lat, data.location.lon],
  );

  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      maxTileCacheSize: 0,
      transformRequest: (url: string, resourceType?: string) => {
        if (resourceType === 'Tile' || resourceType === 'Source') {
          // Cache-busting query parameter strictly forces fresh fetch without triggering CORS preflight rejections
          const sep = url.includes('?') ? '&' : '?';
          return {
            url: `${url}${sep}_nocache=${Date.now()}`,
          };
        }
        return { url };
      },
      style: {
        version: 8,
        glyphs: OPENFREEMAP_LABELS_CONFIG.glyphs,
        sources: {
          satellite: {
            type: 'raster',
            tiles: imageryConfig.tiles,
            tileSize: imageryConfig.tileSize,
            maxzoom: imageryConfig.maxzoom,
            attribution: imageryConfig.attribution,
          },
        },
        layers: [
          {
            id: 'satellite-base',
            type: 'raster',
            source: 'satellite',
            paint: {
              'raster-fade-duration': 0,
            },
          },
        ],
      },
      center: [data.location.lon, data.location.lat],
      zoom: 19,
      pitch: pitch3D ? 38 : 0,
      bearing: -15,
    });

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');

    map.on('load', () => {
      // 1. Sources
      map.addSource('src-buildings', { type: 'geojson', data: data.geojson.buildings as never });
      map.addSource('src-trees', { type: 'geojson', data: data.geojson.trees as never });
      map.addSource('src-roof-facets', { type: 'geojson', data: data.geojson.roof_facets as never });
      map.addSource('src-usable-area', { type: 'geojson', data: data.geojson.usable_area as never });
      map.addSource('src-panels', { type: 'geojson', data: data.geojson.panels as never });

      // 2. 3D Building Extrusions (split target vs neighbors because fill-extrusion-opacity requires a scalar)
      map.addLayer({
        id: 'layer-buildings-neighbors',
        type: 'fill-extrusion',
        source: 'src-buildings',
        filter: ['!=', ['get', 'role'], 'target'],
        paint: {
          'fill-extrusion-color': '#64748b',
          'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 8.0],
          'fill-extrusion-base': 0,
          'fill-extrusion-opacity': 0.72,
        },
      });
      map.addLayer({
        id: 'layer-buildings-target',
        type: 'fill-extrusion',
        source: 'src-buildings',
        filter: ['==', ['get', 'role'], 'target'],
        paint: {
          'fill-extrusion-color': '#0284c7',
          'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 8.0],
          'fill-extrusion-base': 0,
          'fill-extrusion-opacity': 0.22,
        },
      });

      // 3. Trees
      map.addLayer({
        id: 'layer-trees',
        type: 'fill',
        source: 'src-trees',
        paint: {
          'fill-color': '#16a34a',
          'fill-opacity': 0.6,
          'fill-outline-color': '#14532d',
        },
      });

      // 4. Roof Facets Outline
      map.addLayer({
        id: 'layer-roof_facets',
        type: 'line',
        source: 'src-roof-facets',
        paint: {
          'line-color': '#f59e0b',
          'line-width': 2.5,
          'line-dasharray': [2, 1],
        },
      });

      // 5. Usable Area Polygon
      map.addLayer({
        id: 'layer-usable_area',
        type: 'fill',
        source: 'src-usable-area',
        paint: {
          'fill-color': '#0284c7',
          'fill-opacity': 0.22,
          'fill-outline-color': '#0284c7',
        },
      });

      // 6. Solar Panels (Heatmap color ramp based on solar_access)
      const heatmapColorExpression: maplibregl.ExpressionSpecification = [
        'interpolate',
        ['linear'],
        ['coalesce', ['get', 'solar_access'], 0.62],
        0.56, '#ea580c', // Deep orange for lowest solar access (~56%)
        0.61, '#f59e0b', // Amber (~61%)
        0.65, '#eab308', // Gold (~65%)
        0.68, '#84cc16', // Bright lime-green for highest solar access (>68%)
      ];

      map.addLayer({
        id: 'layer-panels',
        type: 'fill',
        source: 'src-panels',
        paint: {
          'fill-color': colorMode === 'heatmap' ? heatmapColorExpression : '#1d4ed8',
          'fill-opacity': 0.92,
          'fill-outline-color': '#0f172a',
        },
      });

      // 7. Exclusions / Keep-Out Layer
      map.addSource('src-exclusions', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'layer-exclusions',
        type: 'fill',
        source: 'src-exclusions',
        paint: {
          'fill-color': '#ef4444',
          'fill-opacity': 0.38,
          'fill-outline-color': '#b91c1c',
        },
      });

      // 7. OpenFreeMap Vector Street & Place Labels (key-less, watermark-free over aerial imagery)
      map.addSource(OPENFREEMAP_LABELS_CONFIG.sourceId, {
        type: 'vector',
        url: OPENFREEMAP_LABELS_CONFIG.tileJsonUrl,
      });
      map.addLayer({
        id: OPENFREEMAP_LABELS_CONFIG.roadLayerId,
        type: 'symbol',
        source: OPENFREEMAP_LABELS_CONFIG.sourceId,
        'source-layer': 'transportation_name',
        minzoom: 13,
        layout: {
          'symbol-placement': 'line',
          'text-field': ['coalesce', ['get', 'name:en'], ['get', 'name']],
          'text-font': OPENFREEMAP_LABELS_CONFIG.font,
          'text-size': 12,
          'text-letter-spacing': 0.04,
        },
        paint: {
          'text-color': '#ffffff',
          'text-halo-color': 'rgba(15, 23, 42, 0.88)',
          'text-halo-width': 1.8,
        },
      });
      map.addLayer({
        id: OPENFREEMAP_LABELS_CONFIG.placeLayerId,
        type: 'symbol',
        source: OPENFREEMAP_LABELS_CONFIG.sourceId,
        'source-layer': 'place',
        minzoom: 10,
        layout: {
          'text-field': ['coalesce', ['get', 'name:en'], ['get', 'name']],
          'text-font': OPENFREEMAP_LABELS_CONFIG.font,
          'text-size': 13,
        },
        paint: {
          'text-color': '#fef08a',
          'text-halo-color': 'rgba(15, 23, 42, 0.9)',
          'text-halo-width': 2,
        },
      });

      // Keep-Out Map Click Handler
      map.on('click', (ev) => {
        if (drawingRef.current) {
          setKeepOutPts((prev) => [...prev, [ev.lngLat.lng, ev.lngLat.lat]]);
        }
      });

      // Fit bounds
      const bounds = collectBounds(data);
      if (bounds) {
        map.fitBounds(bounds, { padding: 48, maxZoom: 20.2, duration: 0 });
      }

      // Interactivity: Panel and Building Hover/Click
      for (const layerId of ['layer-panels', 'layer-buildings-target', 'layer-buildings-neighbors', 'layer-trees']) {
        map.on('mousemove', layerId, (ev) => {
          const feat = ev.features?.[0];
          if (feat?.properties) {
            setHoveredInfo({
              layer: layerId.startsWith('layer-buildings') ? 'layer-buildings' : layerId,
              ...feat.properties,
            });
            map.getCanvas().style.cursor = 'pointer';
          }
        });

        map.on('mouseleave', layerId, () => {
          setHoveredInfo(null);
          map.getCanvas().style.cursor = '';
        });

        map.on('click', layerId, (ev) => {
          const feat = ev.features?.[0];
          if (feat?.properties) {
            setSelectedInfo(feat.properties);
            if (layerId === 'layer-panels' && feat.properties.panel_id) {
              onSelectPanel?.(String(feat.properties.panel_id));
            }
          }
        });
      }
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [data]);

  // Update panel color mode when toggled
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('layer-panels')) return;

    if (colorMode === 'heatmap') {
      map.setPaintProperty('layer-panels', 'fill-color', [
        'interpolate',
        ['linear'],
        ['coalesce', ['get', 'solar_access'], 0.62],
        0.56, '#ea580c',
        0.61, '#f59e0b',
        0.65, '#eab308',
        0.68, '#84cc16',
      ]);
    } else {
      map.setPaintProperty('layer-panels', 'fill-color', '#1d4ed8');
    }
  }, [colorMode]);

  function toggleLayer(key: LayerKey) {
    setVisible((prev) => {
      const next = !prev[key];
      const map = mapRef.current;
      const layerIds =
        key === 'buildings'
          ? ['layer-buildings-target', 'layer-buildings-neighbors']
          : [`layer-${key}`];
      for (const layerId of layerIds) {
        if (map?.getLayer(layerId)) {
          map.setLayoutProperty(layerId, 'visibility', next ? 'visible' : 'none');
        }
      }
      return { ...prev, [key]: next };
    });
  }

  function togglePitch() {
    const map = mapRef.current;
    if (!map) return;
    const next = !pitch3D;
    setPitch3D(next);
    map.easeTo({ pitch: next ? 38 : 0, duration: 600 });
  }

  function resetCamera() {
    const map = mapRef.current;
    if (!map) return;
    const bounds = collectBounds(data);
    if (bounds) {
      map.fitBounds(bounds, { padding: 48, maxZoom: 20, duration: 600 });
    }
  }

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const src = map.getSource('src-exclusions') as maplibregl.GeoJSONSource | undefined;
    if (!src) return;

    const features: unknown[] = [];
    for (const ex of exclusions) {
      if (ex.length >= 3) {
        features.push({
          type: 'Feature',
          geometry: { type: 'Polygon', coordinates: [[...ex, ex[0]]] },
          properties: { role: 'exclusion' },
        });
      }
    }
    if (keepOutPts.length >= 3) {
      features.push({
        type: 'Feature',
        geometry: { type: 'Polygon', coordinates: [[...keepOutPts, keepOutPts[0]]] },
        properties: { role: 'drawing' },
      });
    }
    src.setData({ type: 'FeatureCollection', features: features as never });
  }, [exclusions, keepOutPts]);

  function handleFinishKeepOut() {
    if (keepOutPts.length >= 3) {
      onAddExclusion?.(keepOutPts);
    }
    setKeepOutPts([]);
    setDrawingKeepOut(false);
  }

  function handleCancelKeepOut() {
    setKeepOutPts([]);
    setDrawingKeepOut(false);
  }

  return (
    <div style={{ position: 'relative', width: '100%', height }}>
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} />

      {/* Layer Toggles & View Controls Header */}
      <Map2DToolbar
        visible={visible}
        onToggleLayer={toggleLayer}
        colorMode={colorMode}
        onToggleColorMode={() => setColorMode((m) => (m === 'heatmap' ? 'uniform' : 'heatmap'))}
        pitch3D={pitch3D}
        onTogglePitch={togglePitch}
        onResetCamera={resetCamera}
        drawingKeepOut={drawingKeepOut}
        keepOutPtsCount={keepOutPts.length}
        onStartKeepOut={() => {
          setDrawingKeepOut(true);
          setKeepOutPts([]);
        }}
        onFinishKeepOut={handleFinishKeepOut}
        onCancelKeepOut={handleCancelKeepOut}
        exclusionsCount={exclusions.length}
        onClearExclusions={onClearExclusions}
      />

      {/* Solar Heatmap Legend (Bottom Right) */}
      {colorMode === 'heatmap' && (
        <div
          style={{
            position: 'absolute',
            bottom: 12,
            right: 12,
            background: 'rgba(15, 23, 42, 0.90)',
            color: '#f8fafc',
            padding: '6px 10px',
            borderRadius: 8,
            fontSize: 11,
            display: 'flex',
            flexDirection: 'column',
            gap: 4,
            boxShadow: 'var(--shadow-md)',
            zIndex: 10,
          }}
        >
          <div style={{ fontWeight: 600, fontSize: 10.5, color: '#94a3b8' }}>
            Solar Access Irradiance
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ color: '#ea580c', fontWeight: 600 }}>56%</span>
            <div
              style={{
                width: 90,
                height: 7,
                borderRadius: 4,
                background: 'linear-gradient(to right, #ea580c, #f59e0b, #eab308, #84cc16)',
              }}
            />
            <span style={{ color: '#84cc16', fontWeight: 600 }}>69%+</span>
          </div>
        </div>
      )}

      {/* Real-time Hover Inspector Floating Badge */}
      {hoveredInfo && (
        <div
          style={{
            position: 'absolute',
            bottom: 12,
            left: 12,
            background: 'rgba(15, 23, 42, 0.94)',
            color: '#ffffff',
            padding: '8px 12px',
            borderRadius: 8,
            fontSize: 12,
            boxShadow: 'var(--shadow-md)',
            zIndex: 15,
            pointerEvents: 'none',
            maxWidth: 280,
          }}
          className="tabular-nums"
        >
          {hoveredInfo.layer === 'layer-panels' ? (
            <div>
              <div style={{ fontWeight: 700, color: '#f59e0b', marginBottom: 2 }}>
                {String(hoveredInfo.panel_id).toUpperCase()} &middot; {String(hoveredInfo.orientation)}
              </div>
              <div style={{ display: 'flex', gap: 12, color: '#e2e8f0', fontSize: 11.5 }}>
                <span>Access: <strong>{((Number(hoveredInfo.solar_access) || 0) * 100).toFixed(1)}%</strong></span>
                <span>Annual: <strong>{Number(hoveredInfo.estimated_annual_kwh).toFixed(1)} kWh</strong></span>
                <span><strong>{String(hoveredInfo.watts)}W</strong></span>
              </div>
            </div>
          ) : hoveredInfo.layer === 'layer-buildings' ? (
            <div>
              <div style={{ fontWeight: 700, color: hoveredInfo.role === 'target' ? '#38bdf8' : '#94a3b8' }}>
                {hoveredInfo.name ? String(hoveredInfo.name) : (hoveredInfo.role === 'target' ? 'TARGET BUILDING' : 'NEIGHBOR BUILDING')}
              </div>
              <div style={{ color: '#cbd5e1', fontSize: 11.5 }}>
                {Boolean(hoveredInfo.name) && hoveredInfo.role === 'target' && (
                  <span style={{ color: '#38bdf8', display: 'block', fontSize: 10.5, marginBottom: 2 }}>Target Building</span>
                )}
                Height: <strong>{String(hoveredInfo.height_m)} meters</strong>
                {hoveredInfo.osm_id ? ` (OSM #${String(hoveredInfo.osm_id)})` : ''}
              </div>
            </div>
          ) : (
            <div>Tree Obstacle</div>
          )}
        </div>
      )}

      {/* Selected Feature Modal / Detail Card */}
      {selectedInfo && (
        <div
          style={{
            position: 'absolute',
            top: 56,
            left: 10,
            background: 'rgba(255, 255, 255, 0.97)',
            color: 'var(--text-primary)',
            padding: '10px 14px',
            borderRadius: 8,
            fontSize: 12,
            boxShadow: 'var(--shadow-md)',
            border: '1px solid var(--border-subtle)',
            zIndex: 15,
            minWidth: 220,
          }}
          className="tabular-nums"
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
            <strong style={{ fontSize: 13 }}>Selected Entity</strong>
            <button
              type="button"
              onClick={() => setSelectedInfo(null)}
              style={{
                background: 'none',
                border: 'none',
                color: 'var(--text-muted)',
                cursor: 'pointer',
                fontSize: 14,
                lineHeight: 1,
              }}
            >
              &times;
            </button>
          </div>
          {Object.entries(selectedInfo).map(([k, v]) => (
            <div key={k} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, padding: '2px 0' }}>
              <span style={{ color: 'var(--text-secondary)' }}>{k}:</span>
              <strong>{String(v)}</strong>
            </div>
          ))}
        </div>
      )}

      {/* Active Aerial Imagery & Map Labels Provider Attribution */}
      <div
        style={{
          position: 'absolute',
          bottom: 10,
          right: 10,
          background: 'rgba(15, 23, 42, 0.78)',
          color: '#cbd5e1',
          fontSize: 10.5,
          padding: '4px 9px',
          borderRadius: 4,
          zIndex: 10,
          pointerEvents: 'none',
          backdropFilter: 'blur(4px)',
          border: '1px solid rgba(255, 255, 255, 0.12)',
        }}
      >
        Aerial: <strong style={{ color: '#ffffff' }}>{imageryConfig.providerName}</strong>
      </div>
    </div>
  );
};
