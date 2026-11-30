import React, { useRef, useState } from 'react';
import {
  Box,
  Columns,
  Map as MapIcon,
  Printer,
  RefreshCw,
  Sun,
  AlertCircle,
  Building2,
  Code2,
} from 'lucide-react';
import type { QuoteRequest, QuoteResponseData } from './types/solar';
import { fetch3dMeshGlb, fetchSolarQuote } from './api/solarClient';
import { SiteInputPanel } from './components/SiteInputPanel';
import { Map2DViewer } from './components/Map2DViewer';
import { Model3DViewer } from './components/Model3DViewer';
import { QuoteReportPanel } from './components/QuoteReportPanel';
import { JsonResponseViewer } from './components/JsonResponseViewer';
import { ErrorBoundary } from './components/ErrorBoundary';

export const App: React.FC = () => {
  const [viewMode, setViewMode] = useState<'2d' | '3d' | 'split' | 'json'>('2d');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [quoteData, setQuoteData] = useState<QuoteResponseData | null>(null);
  const [glbBuffer, setGlbBuffer] = useState<ArrayBuffer | null>(null);
  const [lastReq, setLastReq] = useState<QuoteRequest | null>(null);
  const [selectedPanelId, setSelectedPanelId] = useState<string | null>(null);
  const [exclusions, setExclusions] = useState<[number, number][][]>([]);
  const [customFootprint, setCustomFootprint] = useState<[number, number][] | null>(null);
  const [nudgeOffset, setNudgeOffset] = useState<{ east: number; north: number }>({ east: 0, north: 0 });
  const abortRef = useRef<AbortController | null>(null);

  async function runAnalysis(req: QuoteRequest) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLastReq(req);
    setLoading(true);
    setError(null);
    setSelectedPanelId(null);

    try {
      const [quoteRes, meshRes] = await Promise.allSettled([
        fetchSolarQuote(req, controller.signal),
        fetch3dMeshGlb(req, controller.signal),
      ]);

      if (controller.signal.aborted) return;

      if (quoteRes.status === 'rejected') {
        const reason = quoteRes.reason;
        throw reason instanceof Error ? reason : new Error(String(reason));
      }

      setQuoteData(quoteRes.value);
      setGlbBuffer(meshRes.status === 'fulfilled' ? meshRes.value : null);
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      setError(err instanceof Error ? err.message : 'Unexpected error analyzing site.');
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  function handleSwitchPhase(phase: 'three') {
    if (!lastReq) return;
    const updatedReq: QuoteRequest = {
      ...lastReq,
      grid_phase: phase,
    };
    runAnalysis(updatedReq);
  }

  function handleAddExclusion(poly: [number, number][]) {
    const updated = [...exclusions, poly];
    setExclusions(updated);
    if (lastReq) {
      runAnalysis({
        ...lastReq,
        exclusion_polygons: updated,
      });
    }
  }

  function handleClearExclusions() {
    setExclusions([]);
    if (lastReq) {
      const { exclusion_polygons: _, ...rest } = lastReq;
      runAnalysis(rest as QuoteRequest);
    }
  }

  function handleSaveCustomFootprint(polygon: [number, number][]) {
    setCustomFootprint(polygon);
    if (lastReq) {
      runAnalysis({
        ...lastReq,
        custom_footprint: polygon,
      });
    }
  }

  function handleResetCustomFootprint() {
    setCustomFootprint(null);
    if (lastReq) {
      const { custom_footprint: _, ...rest } = lastReq;
      runAnalysis(rest as QuoteRequest);
    }
  }

  function handleSelectBuilding(buildingId: string) {
    if (!lastReq) return;
    setNudgeOffset({ east: 0, north: 0 });
    runAnalysis({
      ...lastReq,
      target_building_id: buildingId,
      nudge_east_m: 0,
      nudge_north_m: 0,
    });
  }

  function handleNudge(deltaEastM: number, deltaNorthM: number) {
    if (!lastReq) return;
    const nextEast = Math.round((nudgeOffset.east + deltaEastM) * 10) / 10;
    const nextNorth = Math.round((nudgeOffset.north + deltaNorthM) * 10) / 10;
    setNudgeOffset({ east: nextEast, north: nextNorth });
    runAnalysis({
      ...lastReq,
      nudge_east_m: nextEast,
      nudge_north_m: nextNorth,
    });
  }

  function handlePrint() {
    window.print();
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-brand">
          <Sun size={20} color="var(--color-olive)" />
          <span>Panpro Solar API</span>
          <span className="topbar-badge">Solar CAD &amp; Quotation Engine</span>
        </div>

        {quoteData && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div style={{ fontSize: 13, color: 'var(--text-secondary)' }} className="tabular-nums">
              {quoteData.location.building_name ? (
                <>
                  <strong style={{ color: 'var(--text-primary)', fontWeight: 500 }}>{quoteData.location.building_name}</strong> &middot;{' '}
                </>
              ) : null}
              mode: <strong style={{ color: 'var(--text-primary)', fontWeight: 500 }}>{quoteData.data_mode}</strong> &middot;{' '}
              {quoteData.location.lat.toFixed(5)}, {quoteData.location.lon.toFixed(5)} &middot;{' '}
              <strong style={{ color: 'var(--color-slate-blue)', fontWeight: 500 }}>{quoteData.placement.total_capacity_kwp} kWp</strong>
            </div>
            <button
              type="button"
              className="btn no-print"
              onClick={handlePrint}
              style={{ padding: '6px 16px', fontSize: 13 }}
              title="Print formal client engineering quotation"
            >
              <Printer size={13} />
              Print Quote
            </button>
          </div>
        )}
      </header>

      <main className="workspace-grid">
        <div className="site-input-sidebar">
          <SiteInputPanel loading={loading} onSubmit={runAnalysis} />
        </div>

        <section style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
          {/* Error State */}
          {error && (
            <div
              className="card"
              role="alert"
              style={{
                padding: 14,
                borderColor: 'var(--accent-red)',
                background: '#fef2f2',
                color: 'var(--accent-red)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 12,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <AlertCircle size={18} />
                <span>{error}</span>
              </div>
              {lastReq && (
                <button type="button" className="btn" onClick={() => runAnalysis(lastReq)}>
                  <RefreshCw size={13} />
                  Retry
                </button>
              )}
            </div>
          )}

          {/* Loading State */}
          {loading && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="card skeleton" style={{ height: 480 }} />
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
                <div className="card skeleton" style={{ height: 84 }} />
                <div className="card skeleton" style={{ height: 84 }} />
                <div className="card skeleton" style={{ height: 84 }} />
              </div>
            </div>
          )}

          {/* Empty State */}
          {!loading && !quoteData && !error && (
            <div
              className="card"
              style={{
                padding: 48,
                textAlign: 'center',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 12,
              }}
            >
              <div
                style={{
                  width: 56,
                  height: 56,
                  borderRadius: '50%',
                  background: 'var(--bg-sand-bed)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Sun size={28} color="var(--color-olive)" />
              </div>
              <h2 style={{ margin: 0, fontSize: 20, fontWeight: 500, color: 'var(--text-primary)' }}>Ready to Analyze a Solar Site</h2>
              <p style={{ margin: 0, maxWidth: 480, color: 'var(--text-secondary)', lineHeight: 1.75 }}>
                Enter an address or coordinates on the left to
                generate a 2D solar heatmap, 3D extruded digital twin, and full 25-year financial quotation.
              </p>
            </div>
          )}

          {/* Success State */}
          {!loading && quoteData && (
            <>
              {/* Viewport Card with View Controls */}
              <div className="card" style={{ overflow: 'hidden' }}>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    padding: '10px 14px',
                    borderBottom: '1px solid var(--border-subtle)',
                    background: 'var(--bg-surface)',
                    flexWrap: 'wrap',
                    gap: 8,
                  }}
                >
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0, maxWidth: '60%' }}>
                    {quoteData.location.building_name && (
                      <div style={{ fontSize: 13.5, fontWeight: 500, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: 6, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        <Building2 size={14} color="var(--color-olive)" style={{ flexShrink: 0 }} />
                        <span>{quoteData.location.building_name}</span>
                      </div>
                    )}
                    <div style={{ fontSize: 12, color: quoteData.location.building_name ? 'var(--text-secondary)' : 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {quoteData.location.address ?? `${quoteData.location.lat.toFixed(5)}, ${quoteData.location.lon.toFixed(5)}`}
                    </div>
                  </div>

                  <div className="segmented-control">
                    <button
                      type="button"
                      className={`segmented-item ${viewMode === '2d' ? 'segmented-item-active' : ''}`}
                      onClick={() => setViewMode('2d')}
                    >
                      <MapIcon size={13} />
                      2D Heatmap
                    </button>
                    <button
                      type="button"
                      className={`segmented-item ${viewMode === '3d' ? 'segmented-item-active' : ''}`}
                      onClick={() => setViewMode('3d')}
                    >
                      <Box size={13} />
                      3D Model
                    </button>
                    <button
                      type="button"
                      className={`segmented-item ${viewMode === 'split' ? 'segmented-item-active' : ''}`}
                      onClick={() => setViewMode('split')}
                      title="Side-by-side 2D layout and 3D digital twin"
                    >
                      <Columns size={13} />
                      Dual Split
                    </button>
                    <button
                      type="button"
                      className={`segmented-item ${viewMode === 'json' ? 'segmented-item-active' : ''}`}
                      onClick={() => setViewMode('json')}
                      title="View and export building JSON response"
                    >
                      <Code2 size={13} />
                      JSON Data
                    </button>
                  </div>
                </div>

                {/* Viewport Content */}
                <ErrorBoundary
                  key={`${viewMode}-${quoteData.location.lat}-${quoteData.location.lon}`}
                  fallbackTitle="Map, 3D viewport, or JSON viewer failed to render"
                >
                  {viewMode === '2d' && (
                    <Map2DViewer
                      data={quoteData}
                      height={460}
                      selectedPanelId={selectedPanelId}
                      onSelectPanel={setSelectedPanelId}
                      onAddExclusion={handleAddExclusion}
                      exclusions={exclusions}
                      onClearExclusions={handleClearExclusions}
                      customFootprint={customFootprint}
                      onSaveCustomFootprint={handleSaveCustomFootprint}
                      onResetCustomFootprint={handleResetCustomFootprint}
                      onSelectBuilding={handleSelectBuilding}
                      onNudge={handleNudge}
                      nudgeOffset={nudgeOffset}
                    />
                  )}

                  {viewMode === '3d' && (
                    <Model3DViewer glbBuffer={glbBuffer} />
                  )}

                  {viewMode === 'split' && (
                    <div className="viewport-split-container">
                      <div style={{ borderRight: '1px solid var(--border-subtle)', height: '100%', position: 'relative' }}>
                        <Map2DViewer
                          data={quoteData}
                          height="100%"
                          selectedPanelId={selectedPanelId}
                          onSelectPanel={setSelectedPanelId}
                          onAddExclusion={handleAddExclusion}
                          exclusions={exclusions}
                          onClearExclusions={handleClearExclusions}
                          onSelectBuilding={handleSelectBuilding}
                          onNudge={handleNudge}
                          nudgeOffset={nudgeOffset}
                        />
                      </div>
                      <div style={{ height: '100%' }}>
                        <Model3DViewer glbBuffer={glbBuffer} />
                      </div>
                    </div>
                  )}

                  {viewMode === 'json' && (
                    <JsonResponseViewer data={quoteData} />
                  )}
                </ErrorBoundary>
              </div>

              {/* Quotation & Engineering Report Panel */}
              <QuoteReportPanel
                data={quoteData}
                selectedPanelId={selectedPanelId}
                onSwitchPhase={handleSwitchPhase}
                onSelectPanel={setSelectedPanelId}
              />
            </>
          )}
        </section>
      </main>
    </div>
  );
};
