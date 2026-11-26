import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { Flame, Layers, RotateCcw } from 'lucide-react';
import type { QuoteResponseData } from '../types/solar';

interface Map2DViewerProps {
  data: QuoteResponseData;
  height?: number | string;
  selectedPanelId?: string | null;
  onSelectPanel?: (panelId: string | null) => void;
}

type LayerKey = 'buildings' | 'trees' | 'roof_facets' | 'usable_area' | 'panels';

const LAYER_LABELS: Record<LayerKey, { label: string; color: string }> = {
  buildings: { label: 'Buildings (3D)', color: '#64748b' },
  trees: { label: 'Trees', color: '#16a34a' },
  roof_facets: { label: 'Roof Facet', color: '#f59e0b' },
  usable_area: { label: 'Usable Area', color: '#0ea5e9' },
  panels: { label: 'Solar Panels', color: '#eab308' },
};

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
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);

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

  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            attribution: '&copy; OpenStreetMap contributors',
          },
        },
        layers: [{ id: 'osm-base', type: 'raster', source: 'osm' }],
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

      // 2. 3D Building Extrusions (Target vs Neighbors)
      map.addLayer({
        id: 'layer-buildings',
        type: 'fill-extrusion',
        source: 'src-buildings',
        paint: {
          'fill-extrusion-color': [
            'case',
            ['==', ['get', 'role'], 'target'],
            '#0284c7', // vibrant cyan/blue for target building
            '#64748b', // slate for surrounding neighbors
          ],
          'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 8.0],
          'fill-extrusion-base': 0,
          'fill-extrusion-opacity': 0.82,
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

      // Fit bounds
      const bounds = collectBounds(data);
      if (bounds) {
        map.fitBounds(bounds, { padding: 48, maxZoom: 20.2, duration: 0 });
      }

      // Interactivity: Panel and Building Hover/Click
      for (const layerId of ['layer-panels', 'layer-buildings', 'layer-trees']) {
        map.on('mousemove', layerId, (ev) => {
          const feat = ev.features?.[0];
          if (feat?.properties) {
            setHoveredInfo({
              layer: layerId,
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
      const layerId = `layer-${key}`;
      if (map?.getLayer(layerId)) {
        map.setLayoutProperty(layerId, 'visibility', next ? 'visible' : 'none');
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

  return (
    <div style={{ position: 'relative', width: '100%', height }}>
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} />

      {/* Layer Toggles & View Controls Header */}
      <div
        style={{
          position: 'absolute',
          top: 12,
          left: 12,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          gap: 6,
          background: 'rgba(250, 249, 247, 0.94)',
          backdropFilter: 'blur(12px)',
          padding: '6px 12px',
          borderRadius: 'var(--radius-pill)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-sm)',
          zIndex: 10,
          maxWidth: 'calc(100% - 70px)',
        }}
      >
        {(Object.keys(LAYER_LABELS) as LayerKey[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => toggleLayer(key)}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 5,
              border: 'none',
              borderRadius: 'var(--radius-pill)',
              padding: '4px 10px',
              fontSize: 12,
              fontWeight: 400,
              cursor: 'pointer',
              background: visible[key] ? '#ffffff' : 'rgba(61, 74, 92, 0.08)',
              color: 'var(--text-primary)',
              opacity: visible[key] ? 1 : 0.6,
              boxShadow: visible[key] ? '0 1px 4px rgba(61, 74, 92, 0.06)' : 'none',
              transition: 'all 300ms ease',
            }}
          >
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: '50%',
                background: LAYER_LABELS[key].color,
              }}
            />
            {LAYER_LABELS[key].label}
          </button>
        ))}

        <div style={{ width: 1, height: 16, background: 'var(--border-subtle)', margin: '0 4px' }} />

        {/* Heatmap Toggle */}
        <button
          type="button"
          onClick={() => setColorMode((m) => (m === 'heatmap' ? 'uniform' : 'heatmap'))}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            border: '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 8px',
            fontSize: 11,
            fontWeight: 600,
            cursor: 'pointer',
            background: colorMode === 'heatmap' ? '#fef3c7' : '#ffffff',
            color: colorMode === 'heatmap' ? '#92400e' : 'var(--text-secondary)',
          }}
          title="Toggle solar irradiance heatmap color ramp on panels"
        >
          <Flame size={12} color={colorMode === 'heatmap' ? '#d97706' : '#64748b'} />
          Heatmap
        </button>

        {/* 3D Tilt Toggle */}
        <button
          type="button"
          onClick={togglePitch}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            border: '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 8px',
            fontSize: 11,
            fontWeight: 600,
            cursor: 'pointer',
            background: pitch3D ? '#e0f2fe' : '#ffffff',
            color: pitch3D ? '#0369a1' : 'var(--text-secondary)',
          }}
          title="Toggle 3D isometric tilt vs 2D top-down view"
        >
          <Layers size={12} />
          {pitch3D ? '3D Tilt' : '2D Flat'}
        </button>

        {/* Camera Reset */}
        <button
          type="button"
          onClick={resetCamera}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            border: '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 8px',
            fontSize: 11,
            fontWeight: 600,
            cursor: 'pointer',
            background: '#ffffff',
            color: 'var(--text-secondary)',
          }}
          title="Reset camera to site bounds"
        >
          <RotateCcw size={12} />
          Reset
        </button>
      </div>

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
    </div>
  );
};
