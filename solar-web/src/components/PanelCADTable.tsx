import React, { useMemo, useState } from 'react';
import { ChevronDown, ChevronUp, Grid, Search } from 'lucide-react';
import type { GeoJSONFeatureCollection } from '../types/solar';

interface PanelCADTableProps {
  panelsGeoJSON: GeoJSONFeatureCollection;
  selectedPanelId?: string | null;
  onSelectPanel?: (panelId: string | null) => void;
}

interface PanelRow {
  panel_id: string;
  facet_id: string;
  orientation: string;
  watts: number;
  solar_access: number;
  estimated_annual_kwh: number;
}

export const PanelCADTable: React.FC<PanelCADTableProps> = ({
  panelsGeoJSON,
  selectedPanelId,
  onSelectPanel,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [tierFilter, setTierFilter] = useState<'all' | 'high' | 'med' | 'low'>('all');
  const [sortField, setSortField] = useState<'panel_id' | 'solar_access' | 'estimated_annual_kwh'>('estimated_annual_kwh');
  const [sortAsc, setSortAsc] = useState(false);
  const [page, setPage] = useState(0);
  const pageSize = 8;

  // Extract panel records
  const panels: PanelRow[] = useMemo(() => {
    return panelsGeoJSON.features.map((f) => {
      const p = f.properties || {};
      return {
        panel_id: String(p.panel_id || 'panel'),
        facet_id: String(p.facet_id || 'facet-1'),
        orientation: String(p.orientation || 'landscape'),
        watts: Number(p.watts) || 430,
        solar_access: Number(p.solar_access) || 0,
        estimated_annual_kwh: Number(p.estimated_annual_kwh) || 0,
      };
    });
  }, [panelsGeoJSON]);

  // Filtering & Search
  const filteredPanels = useMemo(() => {
    return panels
      .filter((p) => {
        if (searchTerm && !p.panel_id.toLowerCase().includes(searchTerm.toLowerCase())) {
          return false;
        }
        if (tierFilter === 'high') return p.solar_access >= 0.65;
        if (tierFilter === 'med') return p.solar_access >= 0.60 && p.solar_access < 0.65;
        if (tierFilter === 'low') return p.solar_access < 0.60;
        return true;
      })
      .sort((a, b) => {
        let cmp = 0;
        if (sortField === 'panel_id') {
          // Natural numerical sort for "panel-1", "panel-2", "panel-10"
          const numA = parseInt(a.panel_id.replace(/\D/g, ''), 10) || 0;
          const numB = parseInt(b.panel_id.replace(/\D/g, ''), 10) || 0;
          cmp = numA - numB;
        } else {
          cmp = a[sortField] - b[sortField];
        }
        return sortAsc ? cmp : -cmp;
      });
  }, [panels, searchTerm, tierFilter, sortField, sortAsc]);

  const totalPages = Math.ceil(filteredPanels.length / pageSize);
  const paginated = filteredPanels.slice(page * pageSize, (page + 1) * pageSize);

  function toggleSort(field: 'panel_id' | 'solar_access' | 'estimated_annual_kwh') {
    if (sortField === field) {
      setSortAsc(!sortAsc);
    } else {
      setSortField(field);
      setSortAsc(false);
    }
  }

  // Tier counts
  const highCount = panels.filter((p) => p.solar_access >= 0.65).length;
  const medCount = panels.filter((p) => p.solar_access >= 0.60 && p.solar_access < 0.65).length;
  const lowCount = panels.filter((p) => p.solar_access < 0.60).length;

  return (
    <div className="card" style={{ padding: '18px 20px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 14 }}>
          <Grid size={16} color="var(--accent-primary)" />
          <span>Interactive CAD Panel Directory ({panels.length} Modules Placed)</span>
        </div>

        {/* Search input */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <div style={{ position: 'relative', width: 160 }}>
            <Search size={13} style={{ position: 'absolute', left: 8, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
            <input
              type="text"
              placeholder="Search panel..."
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setPage(0);
              }}
              style={{
                width: '100%',
                padding: '4px 8px 4px 26px',
                fontSize: 12,
                borderRadius: 6,
                border: '1px solid var(--border-subtle)',
                background: 'var(--bg-subtle)',
              }}
            />
          </div>
        </div>
      </div>

      {/* Segmented Tier Filters */}
      <div style={{ display: 'flex', gap: 6, marginBottom: 12, flexWrap: 'wrap' }}>
        <button
          type="button"
          onClick={() => { setTierFilter('all'); setPage(0); }}
          className={`btn ${tierFilter === 'all' ? 'btn-primary' : ''}`}
          style={{ fontSize: 12, padding: '4px 12px', borderRadius: 'var(--radius-pill)' }}
        >
          All Panels ({panels.length})
        </button>
        <button
          type="button"
          onClick={() => { setTierFilter('high'); setPage(0); }}
          style={{
            border: 'none',
            fontSize: 12,
            padding: '4px 12px',
            borderRadius: 'var(--radius-pill)',
            background: tierFilter === 'high' ? 'var(--color-slate-blue)' : 'var(--bg-sage-bed)',
            color: tierFilter === 'high' ? 'var(--color-warm-white)' : 'var(--color-slate-blue)',
            cursor: 'pointer',
            transition: 'all 300ms ease',
          }}
        >
          &ge;65% High Access ({highCount})
        </button>
        <button
          type="button"
          onClick={() => { setTierFilter('med'); setPage(0); }}
          style={{
            border: 'none',
            fontSize: 12,
            padding: '4px 12px',
            borderRadius: 'var(--radius-pill)',
            background: tierFilter === 'med' ? 'var(--color-slate-blue)' : 'var(--bg-sand-bed)',
            color: tierFilter === 'med' ? 'var(--color-warm-white)' : 'var(--color-slate-blue)',
            cursor: 'pointer',
            transition: 'all 300ms ease',
          }}
        >
          60%&ndash;65% Moderate ({medCount})
        </button>
        <button
          type="button"
          onClick={() => { setTierFilter('low'); setPage(0); }}
          style={{
            border: 'none',
            fontSize: 12,
            padding: '4px 12px',
            borderRadius: 'var(--radius-pill)',
            background: tierFilter === 'low' ? 'var(--color-slate-blue)' : 'var(--bg-blush-bed)',
            color: tierFilter === 'low' ? 'var(--color-warm-white)' : 'var(--color-slate-blue)',
            cursor: 'pointer',
            transition: 'all 300ms ease',
          }}
        >
          &lt;60% Shaded ({lowCount})
        </button>
      </div>

      {/* CAD Table */}
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }} className="tabular-nums">
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border-subtle)', textAlign: 'left', color: 'var(--text-secondary)' }}>
              <th
                onClick={() => toggleSort('panel_id')}
                style={{ padding: '6px 8px', cursor: 'pointer', userSelect: 'none' }}
              >
                Panel ID {sortField === 'panel_id' && (sortAsc ? <ChevronUp size={12} style={{ verticalAlign: 'middle' }} /> : <ChevronDown size={12} style={{ verticalAlign: 'middle' }} />)}
              </th>
              <th style={{ padding: '6px 8px' }}>Facet</th>
              <th style={{ padding: '6px 8px' }}>Orientation</th>
              <th style={{ padding: '6px 8px' }}>Rating</th>
              <th
                onClick={() => toggleSort('solar_access')}
                style={{ padding: '6px 8px', cursor: 'pointer', userSelect: 'none' }}
              >
                Solar Access {sortField === 'solar_access' && (sortAsc ? <ChevronUp size={12} style={{ verticalAlign: 'middle' }} /> : <ChevronDown size={12} style={{ verticalAlign: 'middle' }} />)}
              </th>
              <th
                onClick={() => toggleSort('estimated_annual_kwh')}
                style={{ padding: '6px 8px', cursor: 'pointer', userSelect: 'none' }}
              >
                Est. Annual Yield {sortField === 'estimated_annual_kwh' && (sortAsc ? <ChevronUp size={12} style={{ verticalAlign: 'middle' }} /> : <ChevronDown size={12} style={{ verticalAlign: 'middle' }} />)}
              </th>
            </tr>
          </thead>
          <tbody>
            {paginated.map((p) => {
              const isSelected = selectedPanelId === p.panel_id;
              const accessBg =
                p.solar_access >= 0.65
                  ? 'var(--bg-sage-bed)'
                  : p.solar_access >= 0.60
                  ? 'var(--bg-sand-bed)'
                  : 'var(--bg-blush-bed)';

              return (
                <tr
                  key={p.panel_id}
                  onClick={() => onSelectPanel?.(isSelected ? null : p.panel_id)}
                  style={{
                    borderBottom: '1px solid var(--border-subtle)',
                    cursor: 'pointer',
                    background: isSelected ? 'var(--bg-sand-bed)' : 'transparent',
                    transition: 'background 0.3s ease',
                  }}
                >
                  <td style={{ padding: '8px 10px', fontWeight: 500, color: 'var(--text-primary)' }}>
                    {p.panel_id}
                  </td>
                  <td style={{ padding: '8px 10px', color: 'var(--text-secondary)' }}>{p.facet_id}</td>
                  <td style={{ padding: '8px 10px', color: 'var(--text-secondary)' }}>{p.orientation}</td>
                  <td style={{ padding: '8px 10px' }}>{p.watts} W</td>
                  <td style={{ padding: '8px 10px' }}>
                    <span style={{ background: accessBg, color: 'var(--color-slate-blue)', padding: '2px 8px', borderRadius: 999, fontSize: 11.5, fontWeight: 500 }}>
                      {(p.solar_access * 100).toFixed(1)}%
                    </span>
                  </td>
                  <td style={{ padding: '8px 10px', fontWeight: 500 }}>
                    {p.estimated_annual_kwh.toFixed(1)} kWh/yr
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Pagination controls */}
      {totalPages > 1 && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10, fontSize: 11.5, color: 'var(--text-secondary)' }}>
          <span>
            Showing {page * pageSize + 1}&ndash;{Math.min(filteredPanels.length, (page + 1) * pageSize)} of {filteredPanels.length} panels
          </span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button
              type="button"
              disabled={page === 0}
              onClick={() => setPage(page - 1)}
              className="btn"
              style={{ padding: '2px 8px', fontSize: 11 }}
            >
              Prev
            </button>
            <span style={{ padding: '2px 6px', fontWeight: 600 }}>
              Page {page + 1} of {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages - 1}
              onClick={() => setPage(page + 1)}
              className="btn"
              style={{ padding: '2px 8px', fontSize: 11 }}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
