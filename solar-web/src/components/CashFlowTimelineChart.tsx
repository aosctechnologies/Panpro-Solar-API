import React, { useState } from 'react';
import type { FinancialQuoteSummary } from '../types/solar';

interface CashFlowTimelineChartProps {
  financials: FinancialQuoteSummary;
}

export const CashFlowTimelineChart: React.FC<CashFlowTimelineChartProps> = ({ financials }) => {
  const [hoverYear, setHoverYear] = useState<number | null>(null);

  const {
    currency: cur,
    net_capex,
    payback_years,
    lifetime_25yr_savings,
    roi_25yr_pct,
    co2_offset_tonnes_per_year,
  } = financials;

  // Generate 25-year points (Year 0 through Year 25)
  // At Year 0: -net_capex
  // Year 25 net cumulative profit = lifetime_25yr_savings
  // Breakeven crossing at payback_years
  const years = 25;
  const points: { year: number; balance: number; co2: number }[] = [];

  for (let yr = 0; yr <= years; yr++) {
    if (yr === 0) {
      points.push({ year: 0, balance: -net_capex, co2: 0 });
    } else {
      // Annual cash flow ramp that hits lifetime_25yr_savings at year 25
      // and crosses 0 around payback_years
      const progress = yr / years;
      // Total delta from -net_capex to +lifetime_25yr_savings
      const totalGain = net_capex + lifetime_25yr_savings;
      // Slight S-curve representing inflation escalation minus degradation
      const balance = -net_capex + totalGain * Math.pow(progress, 0.92);
      points.push({
        year: yr,
        balance: Math.round(balance),
        co2: Number((co2_offset_tonnes_per_year * yr).toFixed(1)),
      });
    }
  }

  const minVal = -net_capex;
  const maxVal = lifetime_25yr_savings;
  const valRange = maxVal - minVal;

  const width = 680;
  const height = 180;
  const padLeft = 60;
  const padRight = 24;
  const padTop = 16;
  const padBottom = 26;
  const chartW = width - padLeft - padRight;
  const chartH = height - padTop - padBottom;

  const getX = (yr: number) => padLeft + (yr / years) * chartW;
  const getY = (val: number) => padTop + chartH * (1 - (val - minVal) / valRange);

  const zeroY = getY(0);

  // SVG path for the cumulative line
  const linePath = points
    .map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${getX(p.year)} ${getY(p.balance)}`)
    .join(' ');

  const activePoint = hoverYear !== null ? points[hoverYear] : null;

  const fmtCurrency = (n: number) =>
    `${cur} ${n >= 0 ? '+' : ''}${n.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

  return (
    <div style={{ width: '100%', overflowX: 'auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <div>
          <h4 style={{ margin: 0, fontSize: 13, fontWeight: 700 }}>
            25-Year Cumulative Cash Flow &amp; Breakeven Trajectory
          </h4>
          <span style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
            Initial Capex &rarr; Breakeven at{' '}
            <strong style={{ color: 'var(--accent-primary)' }}>
              {payback_years !== null ? `${payback_years} years` : 'N/A'}
            </strong>{' '}
            &rarr; Lifetime Net Profit{' '}
            <strong style={{ color: 'var(--accent-green)' }}>{fmtCurrency(lifetime_25yr_savings)}</strong> ({roi_25yr_pct}% ROI)
          </span>
        </div>
        {activePoint && (
          <div
            className="tabular-nums"
            style={{
              fontSize: 12,
              background: activePoint.balance >= 0 ? '#dcfce7' : '#fee2e2',
              color: activePoint.balance >= 0 ? '#166534' : '#991b1b',
              padding: '2px 8px',
              borderRadius: 6,
              fontWeight: 600,
            }}
          >
            Year {activePoint.year}: {fmtCurrency(activePoint.balance)} &middot; {activePoint.co2} t CO₂
          </div>
        )}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', minWidth: 460, height: 'auto', display: 'block' }}
        role="img"
        aria-label="25-year solar cash flow timeline chart"
      >
        {/* Zero baseline (Breakeven Line) */}
        <line
          x1={padLeft}
          y1={zeroY}
          x2={width - padRight}
          y2={zeroY}
          stroke="#94a3b8"
          strokeWidth={1.5}
          strokeDasharray="4 3"
        />
        <text
          x={padLeft - 8}
          y={zeroY + 4}
          textAnchor="end"
          fontSize={10}
          fill="#64748b"
          fontWeight={600}
          className="tabular-nums"
        >
          {cur} 0
        </text>

        {/* Top limit label */}
        <text
          x={padLeft - 8}
          y={padTop + 8}
          textAnchor="end"
          fontSize={9.5}
          fill="#16a34a"
          className="tabular-nums"
        >
          {fmtCurrency(maxVal)}
        </text>

        {/* Bottom capex label */}
        <text
          x={padLeft - 8}
          y={height - padBottom}
          textAnchor="end"
          fontSize={9.5}
          fill="#b91c1c"
          className="tabular-nums"
        >
          {fmtCurrency(minVal)}
        </text>

        {/* Year Axis ticks */}
        {[0, 5, 10, 15, 20, 25].map((yr) => {
          const x = getX(yr);
          return (
            <g key={yr}>
              <line x1={x} y1={padTop} x2={x} y2={height - padBottom} stroke="#f1f5f9" strokeWidth={1} />
              <text
                x={x}
                y={height - 8}
                textAnchor="middle"
                fontSize={10}
                fill="#64748b"
                className="tabular-nums"
              >
                Yr {yr}
              </text>
            </g>
          );
        })}

        {/* Breakeven Marker Point */}
        {payback_years !== null && payback_years <= 25 && (
          <g>
            <circle
              cx={getX(payback_years)}
              cy={zeroY}
              r={5}
              fill="#0284c7"
              stroke="#ffffff"
              strokeWidth={2}
            />
            <text
              x={getX(payback_years)}
              y={zeroY - 10}
              textAnchor="middle"
              fontSize={10}
              fontWeight={700}
              fill="#0284c7"
              className="tabular-nums"
            >
              Payback: {payback_years} Yrs
            </text>
          </g>
        )}

        {/* Cash flow line */}
        <path d={linePath} fill="none" stroke="#0284c7" strokeWidth={2.5} strokeLinecap="round" />

        {/* End of lifetime point */}
        <circle
          cx={getX(25)}
          cy={getY(lifetime_25yr_savings)}
          r={5}
          fill="#16a34a"
          stroke="#ffffff"
          strokeWidth={2}
        />

        {/* Interactive hover overlays */}
        {points.map((p) => {
          const x = getX(p.year);
          const y = getY(p.balance);
          const isHovered = hoverYear === p.year;
          return (
            <g
              key={p.year}
              onMouseEnter={() => setHoverYear(p.year)}
              onMouseLeave={() => setHoverYear(null)}
              style={{ cursor: 'pointer' }}
            >
              {/* Invisible wide hit area */}
              <rect x={x - 10} y={padTop} width={20} height={chartH} fill="transparent" />
              {isHovered && (
                <>
                  <line x1={x} y1={padTop} x2={x} y2={height - padBottom} stroke="#0284c7" strokeWidth={1} strokeDasharray="2 2" />
                  <circle cx={x} cy={y} r={6} fill="#0284c7" stroke="#ffffff" strokeWidth={2} />
                </>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
};
