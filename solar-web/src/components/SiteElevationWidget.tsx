import React from 'react';
import { Building2, Mountain, Trees, ShieldAlert } from 'lucide-react';
import type { BuildingHeightSummary } from '../types/solar';

interface SiteElevationWidgetProps {
  heights: BuildingHeightSummary;
  shadingLossPct: number;
  solarAccessPct: number;
}

export const SiteElevationWidget: React.FC<SiteElevationWidgetProps> = ({
  heights,
  shadingLossPct,
  solarAccessPct,
}) => {
  const {
    target_building_height_m,
    target_eaves_height_m,
    target_roof_peak_m,
    surrounding_buildings_count,
    surrounding_trees_count,
    max_neighbor_height_m,
    max_tree_height_m,
  } = heights;

  const maxHeight = Math.max(30, max_neighbor_height_m * 1.15);
  const elevationDelta = (max_neighbor_height_m - target_building_height_m).toFixed(1);

  // SVG diagram dimensions
  const width = 640;
  const height = 150;
  const groundY = 125;
  const scale = 80 / maxHeight; // pixels per meter

  const targetEavesH = target_eaves_height_m * scale;
  const targetPeakH = target_roof_peak_m * scale;
  const neighborH = max_neighbor_height_m * scale;

  return (
    <div className="card" style={{ padding: '18px 20px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 12, flexWrap: 'wrap' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 500, fontSize: 14, color: 'var(--text-primary)' }}>
            <Mountain size={16} color="var(--color-olive)" />
            <span>Site Elevation &amp; Obstacle Profile</span>
          </div>
          <p style={{ margin: '2px 0 0', fontSize: 12, color: 'var(--text-secondary)' }}>
            Cross-section showing target building roof vs. {surrounding_buildings_count} surrounding obstacles
          </p>
        </div>
        <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
          <span className="badge badge-warning" style={{ fontSize: 10.5, padding: '3px 9px', whiteSpace: 'nowrap', flexShrink: 0 }}>
            <ShieldAlert size={11} />
            {shadingLossPct}% Shading Loss
          </span>
          <span className="badge badge-info" style={{ fontSize: 10.5, padding: '3px 9px', whiteSpace: 'nowrap', flexShrink: 0 }}>
            {(solarAccessPct * 100).toFixed(1)}% Solar Access
          </span>
        </div>
      </div>

      {/* SVG Cross-Section Elevation Graphic */}
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', height: 'auto', display: 'block' }}
        role="img"
        aria-label="Site building elevation and neighbor obstacle cross section"
      >
        {/* Sky gradient background */}
        <defs>
          <linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f0f7ff" />
            <stop offset="100%" stopColor="#ffffff" />
          </linearGradient>
          <linearGradient id="shadeCone" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="rgba(239, 68, 68, 0.18)" />
            <stop offset="100%" stopColor="rgba(239, 68, 68, 0.02)" />
          </linearGradient>
        </defs>

        <rect x={0} y={0} width={width} height={height} fill="url(#skyGrad)" rx={8} />

        {/* Shading Obstruction Ray / Cone */}
        <polygon
          points={`120,${groundY - neighborH} ${width - 120},${groundY - neighborH} 320,${groundY - targetPeakH}`}
          fill="url(#shadeCone)"
        />

        {/* Ground Line */}
        <line x1={20} y1={groundY} x2={width - 20} y2={groundY} stroke="#cbd5e1" strokeWidth={1.5} />
        <text x={30} y={groundY + 14} fontSize={9.5} fill="#94a3b8" fontWeight={500}>
          Ground (0.0 m)
        </text>

        {/* Left Neighbor Obstacle (e.g. 19m - 26m) */}
        <rect
          x={50}
          y={groundY - neighborH * 0.75}
          width={70}
          height={neighborH * 0.75}
          rx={3}
          fill="#94a3b8"
          opacity={0.8}
        />
        <text
          x={85}
          y={groundY - neighborH * 0.75 - 6}
          textAnchor="middle"
          fontSize={10}
          fill="#475569"
          fontWeight={600}
        >
          19.0 m
        </text>

        {/* Right Tallest Neighbor Obstacle (26.0m) */}
        <rect
          x={width - 130}
          y={groundY - neighborH}
          width={80}
          height={neighborH}
          rx={3}
          fill="#64748b"
        />
        <text
          x={width - 90}
          y={groundY - neighborH - 6}
          textAnchor="middle"
          fontSize={10}
          fill="#1e293b"
          fontWeight={700}
        >
          Max: {max_neighbor_height_m} m
        </text>

        {/* Center Target Building */}
        {/* Main Body */}
        <rect
          x={250}
          y={groundY - targetEavesH}
          width={140}
          height={targetEavesH}
          rx={4}
          fill="#0284c7"
        />

        {/* Solar Panels on Roof */}
        <rect
          x={260}
          y={groundY - targetPeakH - 3}
          width={120}
          height={4}
          rx={1.5}
          fill="#f59e0b"
        />
        <text
          x={320}
          y={groundY - targetPeakH - 8}
          textAnchor="middle"
          fontSize={10.5}
          fill="#0369a1"
          fontWeight={700}
        >
          Target Building ({target_building_height_m}m)
        </text>

        {/* Dimension Callout Arrow: Delta (+18m) */}
        <line
          x1={420}
          y1={groundY - targetPeakH}
          x2={420}
          y2={groundY - neighborH}
          stroke="#ef4444"
          strokeWidth={1.5}
          strokeDasharray="3 2"
        />
        <text
          x={426}
          y={(groundY - targetPeakH + groundY - neighborH) / 2 + 4}
          fontSize={10}
          fill="#dc2626"
          fontWeight={700}
        >
          +{elevationDelta} m delta
        </text>
      </svg>

      {/* Warm Metric Sub-Card Grid */}
      <div
        className="card-warm tabular-nums"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))',
          gap: 12,
          marginTop: 14,
          padding: '12px 16px',
          fontSize: 12,
        }}
      >
        <div>
          <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Eaves height</div>
          <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--text-primary)', marginTop: 2 }}>{target_eaves_height_m} m</div>
        </div>
        <div>
          <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Roof peak</div>
          <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--text-primary)', marginTop: 2 }}>{target_roof_peak_m} m</div>
        </div>
        <div>
          <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Neighbor obstacles</div>
          <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--text-primary)', marginTop: 2, display: 'flex', alignItems: 'center', gap: 4 }}>
            <Building2 size={13} color="var(--color-olive)" />
            {surrounding_buildings_count} buildings
          </div>
        </div>
        <div>
          <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Max obstacle height</div>
          <div style={{ fontWeight: 500, fontSize: 14, marginTop: 2, color: 'var(--color-slate-blue)' }}>{max_neighbor_height_m} m</div>
        </div>
        <div>
          <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Tree obstacles</div>
          <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--text-primary)', marginTop: 2, display: 'flex', alignItems: 'center', gap: 4 }}>
            <Trees size={13} color="var(--color-sage)" />
            {surrounding_trees_count} trees {max_tree_height_m > 0 ? `(max ${max_tree_height_m}m)` : ''}
          </div>
        </div>
      </div>
    </div>
  );
};
