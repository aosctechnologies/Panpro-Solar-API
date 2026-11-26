import React from 'react';
import { Compass } from 'lucide-react';
import type { PlacementSummary, RoofFacetSummary } from '../types/solar';

interface RoofFacetCompassWidgetProps {
  facets: RoofFacetSummary[];
  placement: PlacementSummary;
}

export const RoofFacetCompassWidget: React.FC<RoofFacetCompassWidgetProps> = ({
  facets,
  placement,
}) => {
  const primaryFacet = facets[0];
  const azimuth = primaryFacet?.azimuth_deg ?? 180;
  const tilt = primaryFacet?.tilt_deg ?? 0;

  // Cardinal direction label based on azimuth
  const getCardinal = (deg: number) => {
    if (deg >= 337.5 || deg < 22.5) return 'North (0°)';
    if (deg >= 22.5 && deg < 67.5) return 'North-East (45°)';
    if (deg >= 67.5 && deg < 112.5) return 'East (90°)';
    if (deg >= 112.5 && deg < 157.5) return 'South-East (135°)';
    if (deg >= 157.5 && deg < 202.5) return 'True South (180°)';
    if (deg >= 202.5 && deg < 247.5) return 'South-West (225°)';
    if (deg >= 247.5 && deg < 292.5) return 'West (270°)';
    return 'North-West (315°)';
  };

  const packingRatio = (
    (placement.total_usable_area_m2 / Math.max(1, placement.total_roof_area_m2)) * 100
  ).toFixed(1);

  const powerDensity = (
    (placement.total_capacity_kwp * 1000) / Math.max(1, placement.total_usable_area_m2)
  ).toFixed(1);

  const specificYield = (
    placement.estimated_annual_kwh / Math.max(1, placement.total_capacity_kwp)
  ).toFixed(0);

  return (
    <div className="card" style={{ padding: '18px 20px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 14, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 500, fontSize: 14, color: 'var(--text-primary)' }}>
          <Compass size={16} color="var(--color-olive)" />
          <span>Roof Facet Geometry &amp; Solar Orientation</span>
        </div>
        <span className="badge badge-info" style={{ fontSize: 10.5, padding: '3px 9px', whiteSpace: 'nowrap', flexShrink: 0 }}>
          {facets.length} Facet{facets.length > 1 ? 's' : ''} Analyzed
        </span>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: 16, alignItems: 'center' }}>
        {/* Apple-style Compass Rose SVG */}
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
          <svg viewBox="0 0 100 100" style={{ width: 100, height: 100, display: 'block' }}>
            {/* Outer Compass Ring */}
            <circle cx={50} cy={50} r={46} fill="var(--bg-card-warm)" stroke="var(--border-subtle)" strokeWidth={1.5} />
            <circle cx={50} cy={50} r={40} fill="none" stroke="var(--border-subtle)" strokeWidth={0.8} strokeDasharray="2 2" />

            {/* Cardinal Markers */}
            <text x={50} y={15} fontSize={9} textAnchor="middle" fill="var(--text-secondary)" fontWeight={500}>N</text>
            <text x={87} y={53} fontSize={9} textAnchor="middle" fill="var(--text-secondary)" fontWeight={500}>E</text>
            <text x={50} y={92} fontSize={9} textAnchor="middle" fill="var(--color-slate-blue)" fontWeight={600}>S</text>
            <text x={13} y={53} fontSize={9} textAnchor="middle" fill="var(--text-secondary)" fontWeight={500}>W</text>

            {/* Azimuth Indicator Needle rotated to azimuth degrees */}
            <g transform={`rotate(${azimuth}, 50, 50)`}>
              {/* South / Active pointer */}
              <polygon points="50,18 54,50 46,50" fill="var(--color-olive)" />
              {/* Opposite tail */}
              <polygon points="50,82 53,50 47,50" fill="var(--text-muted)" />
              <circle cx={50} cy={50} r={4} fill="#ffffff" stroke="var(--color-slate-blue)" strokeWidth={1.5} />
            </g>
          </svg>
          <span style={{ fontSize: 11, fontWeight: 500, color: 'var(--color-olive)', marginTop: 4 }}>
            {getCardinal(azimuth)}
          </span>
        </div>

        {/* Detailed Geometry & Packing Metrics — Warm Sub-Card */}
        <div
          className="card-warm tabular-nums"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
            gap: 12,
            padding: '14px 16px',
            fontSize: 12.5,
          }}
        >
          <div>
            <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Azimuth &amp; tilt</div>
            <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--text-primary)', marginTop: 2 }}>
              {azimuth}° Azimuth &middot; {tilt}° Pitch
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
              {tilt === 0 ? 'Horizontal flat deck' : `${tilt}° inclined plane`}
            </div>
          </div>

          <div>
            <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Roof packing ratio</div>
            <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--color-slate-blue)', marginTop: 2 }}>
              {packingRatio}% Usable
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
              {placement.total_usable_area_m2} m² of {placement.total_roof_area_m2} m²
            </div>
          </div>

          <div>
            <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Array power density</div>
            <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--text-primary)', marginTop: 2 }}>
              {powerDensity} W/m²
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
              {placement.total_capacity_kwp} kWp on {placement.total_usable_area_m2} m²
            </div>
          </div>

          <div>
            <div style={{ color: 'var(--text-secondary)', fontSize: 11, fontWeight: 400 }}>Specific annual yield</div>
            <div style={{ fontWeight: 500, fontSize: 14, color: 'var(--color-slate-blue)', marginTop: 2 }}>
              {specificYield} kWh/kWp
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
              {Math.round(placement.estimated_annual_kwh).toLocaleString()} kWh facet output
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
