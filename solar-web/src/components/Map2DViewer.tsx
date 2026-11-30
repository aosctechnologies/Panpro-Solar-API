import React, { useEffect, useMemo, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { QuoteResponseData } from '../types/solar';
import { Map2DToolbar, type LayerKey } from './Map2DToolbar';
import { getAerialImageryConfig, OPENFREEMAP_LABELS_CONFIG } from '../utils/aerialImagery';
import { collectBounds, HEATMAP_COLOR_EXPRESSION } from './map2dHelpers';
import { SelectedEntityCard } from './SelectedEntityCard';
import { Map2DLegend } from './Map2DLegend';
import { degreesToMeters, translateFeatureCollection } from '../utils/geoTranslation';

interface Map2DViewerProps {
  data: QuoteResponseData;
  height?: number | string;
  selectedPanelId?: string | null;
  onSelectPanel?: (panelId: string | null) => void;
  onAddExclusion?: (polygon: [number, number][]) => void;
  exclusions?: [number, number][][];
  onClearExclusions?: () => void;
  customFootprint?: [number, number][] | null;
  onSaveCustomFootprint?: (polygon: [number, number][]) => void;
  onResetCustomFootprint?: () => void;
  onSelectBuilding?: (buildingId: string) => void;
  onNudge?: (deltaEastM: number, deltaNorthM: number) => void;
  nudgeOffset?: { east: number; north: number };
}

export const Map2DViewer: React.FC<Map2DViewerProps> = ({
  data,
  height = 460,
  selectedPanelId: _selectedPanelId,
  onSelectPanel,
  onAddExclusion,
  exclusions = [],
  onClearExclusions,
  customFootprint = null,
  onSaveCustomFootprint,
  onResetCustomFootprint,
  onSelectBuilding,
  onNudge,
  nudgeOffset,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [drawingKeepOut, setDrawingKeepOut] = useState(false);
  const [keepOutPts, setKeepOutPts] = useState<[number, number][]>([]);
  const drawingRef = useRef(false);
  drawingRef.current = drawingKeepOut;

  const [editingRoof, setEditingRoof] = useState(false);
  const [editCoords, setEditCoords] = useState<[number, number][]>([]);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const editCoordsRef = useRef<[number, number][]>([]);
  editCoordsRef.current = editCoords;

  // Align / Drag Blueprint mode
  const [alignMode, setAlignMode] = useState(false);
  const alignRef = useRef(false);
  alignRef.current = alignMode;
  const isDraggingBlueprintRef = useRef(false);
  const dragStartCoordsRef = useRef<{ lng: number; lat: number } | null>(null);
  const currentDragDeltaRef = useRef<{ dLng: number; dLat: number }>({ dLng: 0, dLat: 0 });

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

      // 5. Usable Area Polygon (elevated onto rooftop)
      map.addLayer({
        id: 'layer-usable_area',
        type: 'fill-extrusion',
        source: 'src-usable-area',
        paint: {
          'fill-extrusion-color': '#0284c7',
          'fill-extrusion-base': ['coalesce', ['get', 'height_m'], 5.0],
          'fill-extrusion-height': ['+', ['coalesce', ['get', 'height_m'], 5.0], 0.05],
          'fill-extrusion-opacity': 0.30,
        },
      });

      // 6. Solar Panels (Heatmap color ramp elevated on rooftop extrusion)
      map.addLayer({
        id: 'layer-panels',
        type: 'fill-extrusion',
        source: 'src-panels',
        paint: {
          'fill-extrusion-color': colorMode === 'heatmap' ? HEATMAP_COLOR_EXPRESSION : '#1d4ed8',
          'fill-extrusion-base': ['+', ['coalesce', ['get', 'height_m'], 5.0], 0.06],
          'fill-extrusion-height': ['+', ['coalesce', ['get', 'height_m'], 5.0], 0.18],
          'fill-extrusion-opacity': 0.96,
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

      // 8. Active Roof Boundary Editor Layer
      map.addSource('src-roof-editor', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'layer-roof-editor-fill',
        type: 'fill',
        source: 'src-roof-editor',
        paint: {
          'fill-color': '#f59e0b',
          'fill-opacity': 0.28,
        },
      });
      map.addLayer({
        id: 'layer-roof-editor-line',
        type: 'line',
        source: 'src-roof-editor',
        paint: {
          'line-color': '#d97706',
          'line-width': 3,
          'line-dasharray': [3, 2],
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
      const targetBlueprintLayers = ['layer-buildings-target', 'layer-panels', 'layer-usable_area'];

      // Mouse down on target blueprint starts drag when alignMode is active
      for (const tLayer of targetBlueprintLayers) {
        map.on('mousedown', tLayer, (ev) => {
          if (!alignRef.current) return;
          ev.preventDefault();
          isDraggingBlueprintRef.current = true;
          dragStartCoordsRef.current = { lng: ev.lngLat.lng, lat: ev.lngLat.lat };
          currentDragDeltaRef.current = { dLng: 0, dLat: 0 };
          map.dragPan.disable();
          map.getCanvas().style.cursor = 'grabbing';
        });
      }

      // Real-time 60fps translation during mousemove
      map.on('mousemove', (ev) => {
        if (!isDraggingBlueprintRef.current || !dragStartCoordsRef.current) return;
        const dLng = ev.lngLat.lng - dragStartCoordsRef.current.lng;
        const dLat = ev.lngLat.lat - dragStartCoordsRef.current.lat;
        currentDragDeltaRef.current = { dLng, dLat };

        const movedB = translateFeatureCollection(data.geojson.buildings, dLng, dLat, (f) => f.properties?.role === 'target');
        const movedP = translateFeatureCollection(data.geojson.panels, dLng, dLat);
        const movedU = translateFeatureCollection(data.geojson.usable_area, dLng, dLat);
        const movedF = translateFeatureCollection(data.geojson.roof_facets, dLng, dLat);

        (map.getSource('src-buildings') as maplibregl.GeoJSONSource)?.setData(movedB as never);
        (map.getSource('src-panels') as maplibregl.GeoJSONSource)?.setData(movedP as never);
        (map.getSource('src-usable-area') as maplibregl.GeoJSONSource)?.setData(movedU as never);
        (map.getSource('src-roof-facets') as maplibregl.GeoJSONSource)?.setData(movedF as never);
      });

      // Mouse up settles the drag and triggers onNudge
      map.on('mouseup', () => {
        if (!isDraggingBlueprintRef.current) return;
        isDraggingBlueprintRef.current = false;
        map.dragPan.enable();
        map.getCanvas().style.cursor = alignRef.current ? 'grab' : '';

        const { dLng, dLat } = currentDragDeltaRef.current;
        if (Math.abs(dLng) > 1e-7 || Math.abs(dLat) > 1e-7) {
          const { dEastM, dNorthM } = degreesToMeters(dLng, dLat, data.location.lat);
          onNudge?.(dEastM, dNorthM);
        }
      });

      for (const layerId of ['layer-panels', 'layer-buildings-target', 'layer-buildings-neighbors', 'layer-trees']) {
        map.on('mousemove', layerId, (ev) => {
          if (isDraggingBlueprintRef.current) {
            map.getCanvas().style.cursor = 'grabbing';
            return;
          }
          if (alignRef.current && targetBlueprintLayers.includes(layerId)) {
            map.getCanvas().style.cursor = 'grab';
            return;
          }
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
          map.getCanvas().style.cursor = alignRef.current ? 'grab' : '';
        });

        map.on('click', layerId, (ev) => {
          if (alignRef.current) return;
          const feat = ev.features?.[0];
          if (feat?.properties) {
            setSelectedInfo(feat.properties);
            if (layerId === 'layer-panels' && feat.properties.panel_id) {
              onSelectPanel?.(String(feat.properties.panel_id));
            }
            if (layerId === 'layer-buildings-neighbors' && (feat.properties.building_id || feat.properties.osm_id)) {
              const bId = String(feat.properties.building_id || feat.properties.osm_id);
              onSelectBuilding?.(bId);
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

    map.setPaintProperty(
      'layer-panels',
      'fill-extrusion-color',
      colorMode === 'heatmap' ? HEATMAP_COLOR_EXPRESSION : '#1d4ed8'
    );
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

  const targetBuildingCoords = useMemo<[number, number][]>(() => {
    const targetFeature = data.geojson.buildings.features.find(
      (f) => f.properties?.role === 'target',
    );
    if (!targetFeature || !targetFeature.geometry || targetFeature.geometry.type !== 'Polygon') {
      return [];
    }
    const geom = targetFeature.geometry as { coordinates?: [number, number][][] };
    const ring = geom.coordinates?.[0];
    if (!ring || ring.length < 3) return [];
    if (
      ring.length > 3 &&
      ring[0][0] === ring[ring.length - 1][0] &&
      ring[0][1] === ring[ring.length - 1][1]
    ) {
      return ring.slice(0, -1);
    }
    return ring;
  }, [data]);

  function clearMarkers() {
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];
  }

  function handleStartEditRoof() {
    if (targetBuildingCoords.length >= 3) {
      setEditingRoof(true);
      setDrawingKeepOut(false);
      setEditCoords([...targetBuildingCoords]);
    }
  }

  function handleCancelEditRoof() {
    setEditingRoof(false);
    setEditCoords([]);
    clearMarkers();
  }

  function handleFinishEditRoof() {
    if (editCoords.length >= 3) {
      const closed: [number, number][] = [...editCoords, editCoords[0]];
      onSaveCustomFootprint?.(closed);
    }
    setEditingRoof(false);
    clearMarkers();
  }

  function handleResetCustom() {
    setEditingRoof(false);
    setEditCoords([]);
    clearMarkers();
    onResetCustomFootprint?.();
  }

  function handleNudge(dxMeters: number, dyMeters: number) {
    if (editCoords.length < 3) return;
    const lat = data.location.lat;
    const dLat = dyMeters / 111320.0;
    const dLon = dxMeters / (111320.0 * Math.cos((lat * Math.PI) / 180));
    setEditCoords((prev) => prev.map(([lon, l]) => [lon + dLon, l + dLat]));
  }

  // Update src-roof-editor on map whenever editCoords changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const src = map.getSource('src-roof-editor') as maplibregl.GeoJSONSource | undefined;
    if (!src) return;

    if (editingRoof && editCoords.length >= 3) {
      src.setData({
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: {
              type: 'Polygon',
              coordinates: [[...editCoords, editCoords[0]]],
            },
            properties: {},
          },
        ],
      });
    } else {
      src.setData({ type: 'FeatureCollection', features: [] });
    }
  }, [editingRoof, editCoords]);

  // Marker creation & drag management
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !editingRoof || editCoords.length < 3) {
      clearMarkers();
      return;
    }

    clearMarkers();

    // 1. Draggable Vertex Markers
    editCoords.forEach((pt, idx) => {
      const el = document.createElement('div');
      el.className = 'roof-editor-vertex-handle';
      el.style.width = '16px';
      el.style.height = '16px';
      el.style.borderRadius = '50%';
      el.style.backgroundColor = '#ffffff';
      el.style.border = '2.5px solid #d97706';
      el.style.boxShadow = '0 2px 6px rgba(0,0,0,0.4)';
      el.style.cursor = 'grab';
      el.title = `Corner ${idx + 1} (Drag to adjust eave boundary)`;

      const marker = new maplibregl.Marker({ element: el, draggable: true })
        .setLngLat(pt)
        .addTo(map);

      marker.on('drag', () => {
        const lngLat = marker.getLngLat();
        const current = [...editCoordsRef.current];
        current[idx] = [lngLat.lng, lngLat.lat];
        editCoordsRef.current = current;

        const editorSrc = map.getSource('src-roof-editor') as maplibregl.GeoJSONSource | undefined;
        if (editorSrc) {
          editorSrc.setData({
            type: 'FeatureCollection',
            features: [
              {
                type: 'Feature',
                geometry: { type: 'Polygon', coordinates: [[...current, current[0]]] },
                properties: {},
              },
            ],
          });
        }
      });

      marker.on('dragend', () => {
        const lngLat = marker.getLngLat();
        setEditCoords((prev) => {
          const next = [...prev];
          next[idx] = [lngLat.lng, lngLat.lat];
          return next;
        });
      });

      markersRef.current.push(marker);
    });

    // 2. Midpoint "+" Insert Markers
    for (let i = 0; i < editCoords.length; i++) {
      const p1 = editCoords[i];
      const p2 = editCoords[(i + 1) % editCoords.length];
      const mid: [number, number] = [(p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2];

      const midEl = document.createElement('div');
      midEl.className = 'roof-editor-midpoint-handle';
      midEl.style.width = '14px';
      midEl.style.height = '14px';
      midEl.style.borderRadius = '50%';
      midEl.style.backgroundColor = '#fef3c7';
      midEl.style.border = '1.5px solid #b45309';
      midEl.style.display = 'flex';
      midEl.style.alignItems = 'center';
      midEl.style.justifyContent = 'center';
      midEl.style.fontSize = '11px';
      midEl.style.fontWeight = 'bold';
      midEl.style.color = '#b45309';
      midEl.style.cursor = 'pointer';
      midEl.style.boxShadow = '0 1px 4px rgba(0,0,0,0.25)';
      midEl.innerText = '+';
      midEl.title = 'Click to insert a new corner point';

      const insertIdx = i + 1;
      midEl.addEventListener('click', (e) => {
        e.stopPropagation();
        setEditCoords((prev) => {
          const next = [...prev];
          next.splice(insertIdx, 0, mid);
          return next;
        });
      });

      const midMarker = new maplibregl.Marker({ element: midEl })
        .setLngLat(mid)
        .addTo(map);

      markersRef.current.push(midMarker);
    }

    return () => {
      clearMarkers();
    };
  }, [editingRoof, editCoords.length]);

  const nudgeBtnStyle: React.CSSProperties = {
    background: 'rgba(255, 255, 255, 0.12)',
    border: '1px solid rgba(255, 255, 255, 0.25)',
    borderRadius: 4,
    color: '#ffffff',
    fontSize: 12,
    fontWeight: 600,
    padding: '2px 7px',
    cursor: 'pointer',
    lineHeight: 1.2,
  };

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
        editingRoof={editingRoof}
        onStartEditRoof={handleStartEditRoof}
        onFinishEditRoof={handleFinishEditRoof}
        onCancelEditRoof={handleCancelEditRoof}
        hasCustomFootprint={Boolean(customFootprint)}
        onResetCustomFootprint={handleResetCustom}
        alignMode={alignMode}
        onToggleAlignMode={() => setAlignMode((v) => !v)}
        onResetNudge={
          nudgeOffset && (nudgeOffset.east !== 0 || nudgeOffset.north !== 0)
            ? () => onNudge?.(-nudgeOffset.east, -nudgeOffset.north)
            : undefined
        }
        nudgeOffset={nudgeOffset}
      />

      {/* Interactive Roof Boundary Editor Nudge HUD */}
      {editingRoof && (
        <div
          style={{
            position: 'absolute',
            bottom: 24,
            left: '50%',
            transform: 'translateX(-50%)',
            background: 'rgba(15, 23, 42, 0.94)',
            backdropFilter: 'blur(10px)',
            color: '#f8fafc',
            padding: '8px 16px',
            borderRadius: 10,
            fontSize: 12,
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            boxShadow: 'var(--shadow-md)',
            zIndex: 20,
            border: '1px solid rgba(255, 255, 255, 0.15)',
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            <span style={{ fontWeight: 600, color: '#f59e0b' }}>Roof Boundary Editor</span>
            <span style={{ fontSize: 11, color: '#94a3b8' }}>
              Drag corners to align eaves &middot; Click '+' to add corners ({editCoords.length} corners)
            </span>
          </div>

          <div style={{ width: 1, height: 24, background: 'rgba(255, 255, 255, 0.2)' }} />

          {/* Quick Nudge Controls */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ fontSize: 10.5, color: '#cbd5e1', marginRight: 2 }}>Nudge:</span>
            <button
              type="button"
              onClick={() => handleNudge(-0.5, 0)}
              style={nudgeBtnStyle}
              title="Nudge 0.5m West"
            >
              &larr;
            </button>
            <button
              type="button"
              onClick={() => handleNudge(0, 0.5)}
              style={nudgeBtnStyle}
              title="Nudge 0.5m North"
            >
              &uarr;
            </button>
            <button
              type="button"
              onClick={() => handleNudge(0, -0.5)}
              style={nudgeBtnStyle}
              title="Nudge 0.5m South"
            >
              &darr;
            </button>
            <button
              type="button"
              onClick={() => handleNudge(0.5, 0)}
              style={nudgeBtnStyle}
              title="Nudge 0.5m East"
            >
              &rarr;
            </button>
          </div>
        </div>
      )}

      {/* Floating Blueprint Drag Helper Banner */}
      {alignMode && (
        <div
          style={{
            position: 'absolute',
            top: 54,
            left: '50%',
            transform: 'translateX(-50%)',
            background: 'rgba(30, 58, 138, 0.94)',
            color: '#ffffff',
            padding: '6px 16px',
            borderRadius: 20,
            fontSize: 12,
            fontWeight: 500,
            boxShadow: 'var(--shadow-md)',
            zIndex: 12,
            pointerEvents: 'none',
            display: 'flex',
            alignItems: 'center',
            gap: 6,
            backdropFilter: 'blur(4px)',
          }}
        >
          <span>Click &amp; drag the blue blueprint over the roof to align</span>
        </div>
      )}

      {/* Solar Heatmap Legend & Imagery Attribution */}
      <Map2DLegend colorMode={colorMode} providerName={imageryConfig.providerName} />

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
      <SelectedEntityCard
        info={selectedInfo}
        onClose={() => setSelectedInfo(null)}
        onSelectBuilding={onSelectBuilding}
      />

    </div>
  );
};
