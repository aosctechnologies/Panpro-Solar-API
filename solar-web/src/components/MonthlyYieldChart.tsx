import React, { useState } from 'react';
import type { MonthlyEnergyPoint } from '../types/solar';

interface MonthlyYieldChartProps {
  data: MonthlyEnergyPoint[];
}

export const MonthlyYieldChart: React.FC<MonthlyYieldChartProps> = ({ data }) => {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  const maxVal = Math.max(
    100,
    ...data.flatMap((d) => [d.production_kwh, d.consumption_kwh]),
  );

  const width = 680;
  const height = 210;
  const padLeft = 48;
  const padRight = 16;
  const padTop = 20;
  const padBottom = 30;
  const chartW = width - padLeft - padRight;
  const chartH = height - padTop - padBottom;
  const groupW = chartW / Math.max(1, data.length);
  const barW = Math.max(8, groupW * 0.35);

  const active = hoverIndex !== null ? data[hoverIndex] : null;
  const netSurplus = active ? active.production_kwh - active.consumption_kwh : 0;

  return (
    <div style={{ width: '100%', overflowX: 'auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 14, fontWeight: 700 }}>
            Monthly Solar Production vs. Consumption (kWh)
          </h3>
          <span style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
            Hover over any month to view net energy balance and export margins
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          {active && (
            <div
              className="tabular-nums"
              style={{
                fontSize: 12,
                background: netSurplus >= 0 ? '#ecfdf5' : '#fef2f2',
                color: netSurplus >= 0 ? '#047857' : '#b91c1c',
                border: `1px solid ${netSurplus >= 0 ? '#a7f3d0' : '#fecaca'}`,
                padding: '3px 8px',
                borderRadius: 6,
                fontWeight: 600,
              }}
            >
              {active.month}: Prod {active.production_kwh.toLocaleString()} kWh &middot; Cons {active.consumption_kwh} kWh ({netSurplus >= 0 ? '+' : ''}{netSurplus.toFixed(1)} kWh)
            </div>
          )}

          <div style={{ display: 'flex', gap: 12, fontSize: 12, color: 'var(--text-secondary)' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <span style={{ width: 10, height: 10, background: '#0284c7', borderRadius: 2 }} />
              Solar Yield
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <span style={{ width: 10, height: 10, background: '#94a3b8', borderRadius: 2 }} />
              Consumption
            </span>
          </div>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', minWidth: 460, height: 'auto', display: 'block' }}
        role="img"
        aria-label="Monthly solar production versus consumption bar chart"
      >
        {/* Horizontal gridlines */}
        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const y = padTop + chartH * (1 - frac);
          const label = Math.round(maxVal * frac);
          return (
            <g key={frac}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="#f1f5f9" strokeWidth={1} />
              <text
                x={padLeft - 6}
                y={y + 3.5}
                textAnchor="end"
                fontSize={10}
                fill="#64748b"
                className="tabular-nums"
              >
                {label}
              </text>
            </g>
          );
        })}

        {/* Bars */}
        {data.map((d, idx) => {
          const gx = padLeft + idx * groupW + (groupW - barW * 2 - 4) / 2;
          const prodH = (d.production_kwh / maxVal) * chartH;
          const consH = (d.consumption_kwh / maxVal) * chartH;
          const isHovered = hoverIndex === idx;

          return (
            <g
              key={d.month}
              onMouseEnter={() => setHoverIndex(idx)}
              onMouseLeave={() => setHoverIndex(null)}
              style={{ cursor: 'pointer' }}
            >
              {/* Highlight background column on hover */}
              {isHovered && (
                <rect
                  x={padLeft + idx * groupW}
                  y={padTop}
                  width={groupW}
                  height={chartH}
                  fill="#f8fafc"
                  rx={4}
                />
              )}

              {/* Solar Production Bar */}
              <rect
                x={gx}
                y={padTop + chartH - prodH}
                width={barW}
                height={prodH}
                rx={3}
                fill={isHovered ? '#0369a1' : '#0284c7'}
                opacity={hoverIndex === null || isHovered ? 1 : 0.7}
                style={{ transition: 'fill 0.15s ease, opacity 0.15s ease' }}
              />

              {/* Consumption Bar */}
              <rect
                x={gx + barW + 4}
                y={padTop + chartH - consH}
                width={barW}
                height={consH}
                rx={3}
                fill={isHovered ? '#64748b' : '#cbd5e1'}
                opacity={hoverIndex === null || isHovered ? 1 : 0.7}
                style={{ transition: 'fill 0.15s ease, opacity 0.15s ease' }}
              />

              {/* Month Label */}
              <text
                x={gx + barW + 2}
                y={height - 10}
                textAnchor="middle"
                fontSize={10.5}
                fontWeight={isHovered ? 700 : 500}
                fill={isHovered ? 'var(--text-primary)' : '#64748b'}
              >
                {d.month}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};
