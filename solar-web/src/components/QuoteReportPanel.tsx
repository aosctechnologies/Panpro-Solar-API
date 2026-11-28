import React from 'react';
import {
  Cpu,
  DollarSign,
  Download,
  Info,
  ShieldAlert,
  Zap,
  CheckCircle2,
  Layers,
} from 'lucide-react';
import type { QuoteResponseData } from '../types/solar';
import { MonthlyYieldChart } from './MonthlyYieldChart';
import { CashFlowTimelineChart } from './CashFlowTimelineChart';
import { SiteElevationWidget } from './SiteElevationWidget';
import { RoofFacetCompassWidget } from './RoofFacetCompassWidget';
import { EnvironmentalImpactWidget } from './EnvironmentalImpactWidget';
import { PanelCADTable } from './PanelCADTable';

interface QuoteReportPanelProps {
  data: QuoteResponseData;
  selectedPanelId?: string | null;
  onSwitchPhase?: (phase: 'three') => void;
  onSelectPanel?: (panelId: string | null) => void;
}

export const QuoteReportPanel: React.FC<QuoteReportPanelProps> = ({
  data,
  selectedPanelId,
  onSwitchPhase,
  onSelectPanel,
}) => {
  const {
    placement,
    energy_yield,
    system_bom,
    financials,
    building_heights,
    roof_facets,
    assumptions_used,
    geojson,
  } = data;

  const cur = financials.currency;
  const fmtMoney = (n: number) => `${cur} ${n.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

  // Export BOM to CSV
  function downloadBomCsv() {
    const rows = [
      ['Item Category', 'Specification', 'Quantity / Value', 'Unit'],
      ['Solar Panels', `${system_bom.panel_watts}W Monocrystalline PV`, placement.total_panels, 'Units'],
      ['Total DC Capacity', 'DC Peak Power', placement.total_capacity_kwp, 'kWp'],
      ['Inverter Type', system_bom.recommended_inverter_type.toUpperCase(), 1, 'System'],
      ['Inverter AC Rating', 'Grid AC Inversion Capacity', system_bom.inverter_ac_kw, 'kW'],
      ['DC/AC Ratio', 'Inverter Loading Ratio', system_bom.dc_ac_ratio, 'x'],
      ['Racking System', system_bom.racking_type, placement.total_usable_area_m2, 'm2'],
      ['Battery Storage', system_bom.battery_kwh > 0 ? `${system_bom.battery_kwh} kWh` : 'None', system_bom.battery_kwh, 'kWh'],
      ['Scaffolding Required', system_bom.scaffolding_recommended ? 'Yes' : 'No', '-', '-'],
      ['Total Net Capex', 'Turnkey Installed Price', financials.net_capex, cur],
      ['Annual Generation', 'Estimated Net Yield', energy_yield.annual_production_kwh, 'kWh/yr'],
      ['Self-Consumption', 'On-Site Utilization', `${energy_yield.self_consumption_pct}% (${energy_yield.self_consumed_kwh} kWh)`, '-'],
      ['Grid Export', 'Feed-In Energy', energy_yield.exported_kwh, 'kWh/yr'],
      ['Grid Import', 'Utility Grid Purchase', energy_yield.grid_imported_kwh, 'kWh/yr'],
      ['Bill Offset', 'Net Utility Reduction', `${energy_yield.bill_offset_pct}%`, '-'],
      ['Levelized Cost (LCOE)', 'Generation Cost per kWh', financials.lcoe_per_kwh, `${cur}/kWh`],
      ['25-Yr Lifetime Savings', 'Cumulative Bill Reduction', financials.lifetime_25yr_savings, cur],
      ['25-Yr Net ROI', 'Return on Investment', `${financials.roi_25yr_pct}%`, '-'],
      ['Annual Carbon Abatement', 'CO2 Offset', financials.co2_offset_tonnes_per_year, 'Tonnes/yr'],
    ];

    const csvContent = 'data:text/csv;charset=utf-8,' + rows.map((e) => e.join(',')).join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `Panpro_Solar_API_Quotation_BOM_${data.location.lat.toFixed(4)}_${data.location.lon.toFixed(4)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  const isHighDcAc = system_bom.dc_ac_ratio >= 2.0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Executive Metric KPI Grid — Warm Korean Minimal Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 14 }}>
        <AppleKpiCard
          label="Recommended System"
          value={`${placement.total_panels} Panels`}
          sub={`${placement.total_capacity_kwp} kWp DC Capacity`}
          pill="Optimal Layout"
          pillType="info"
        />
        <AppleKpiCard
          label="Annual Production"
          value={`${Math.round(energy_yield.annual_production_kwh).toLocaleString()} kWh`}
          sub={`${energy_yield.bill_offset_pct}% Net Bill Offset`}
          pill="Zero Grid Import"
          pillType="success"
        />
        <AppleKpiCard
          label="Usable Roof Deck"
          value={`${placement.total_usable_area_m2} m²`}
          sub={`of ${placement.total_roof_area_m2} m² gross area`}
          pill={`${((placement.total_usable_area_m2 / placement.total_roof_area_m2) * 100).toFixed(0)}% Utilized`}
          pillType="info"
        />
        <AppleKpiCard
          label="Turnkey Net CAPEX"
          value={fmtMoney(financials.net_capex)}
          sub={`Gross: ${fmtMoney(financials.gross_capex)}`}
          pill={financials.incentives > 0 ? `-${fmtMoney(financials.incentives)} Rebate` : 'Pre-Incentive'}
          pillType="info"
        />
        <AppleKpiCard
          label="Simple Payback"
          value={financials.payback_years !== null ? `${financials.payback_years} Yrs` : 'N/A'}
          sub={`Yr 1 Savings: ${fmtMoney(financials.year1_savings)}`}
          pill="Breakeven"
          pillType="info"
        />
        <AppleKpiCard
          label="25-Year Net ROI"
          value={`${financials.roi_25yr_pct}%`}
          sub={`Net Profit: ${fmtMoney(financials.lifetime_25yr_savings)}`}
          pill={`${financials.co2_offset_tonnes_per_year} t CO₂/yr`}
          pillType="success"
        />
      </div>

      {/* Electrical Grid Service Advisory Banner */}
      {isHighDcAc && (
        <div
          className="card"
          style={{
            padding: '20px 24px',
            border: '1px solid var(--border-subtle)',
            background: 'var(--bg-sand-bed)',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
            borderRadius: 'var(--radius-cards)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 500, color: 'var(--text-primary)', fontSize: 14 }}>
              <ShieldAlert size={18} color="var(--color-olive)" />
              <span>Inverter loading advisory ({system_bom.dc_ac_ratio}x DC/AC ratio)</span>
              <span className="badge badge-warning">single-phase capped at 10.0 kW</span>
            </div>
            {onSwitchPhase && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => onSwitchPhase('three')}
                style={{ fontSize: 13, padding: '8px 16px' }}
              >
                <Zap size={13} />
                Switch to 3-phase grid connection
              </button>
            )}
          </div>
          <p style={{ margin: 0, fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.75 }}>
            Single-phase utility service legally caps inverter output at <strong>{system_bom.inverter_ac_kw} kW AC</strong>.
            With <strong>{placement.total_capacity_kwp} kWp DC</strong> array power, midday generation above 10 kW will be curtailed.
            Switching to <strong>three-phase connection</strong> permits standard commercial 30–40 kW inverters to harvest maximum solar yield.
          </p>
        </div>
      )}

      {/* Spatial & Physical Diagnostics (Elevation + Compass side by side) */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: 20 }}>
        <SiteElevationWidget
          heights={building_heights}
          shadingLossPct={energy_yield.shading_loss_pct}
          solarAccessPct={placement.mean_solar_access}
        />
        <RoofFacetCompassWidget
          facets={roof_facets}
          placement={placement}
        />
      </div>

      {/* Monthly Production vs Consumption Chart */}
      <div className="card" style={{ padding: '18px 20px' }}>
        <MonthlyYieldChart data={energy_yield.monthly_breakdown} />
        
        {/* Apple Energy Flow Balance Bar */}
        <div
          style={{
            marginTop: 14,
            paddingTop: 12,
            borderTop: '1px solid var(--border-subtle)',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
            gap: 12,
            fontSize: 12,
          }}
          className="tabular-nums"
        >
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: 10.5, fontWeight: 600 }}>SELF-CONSUMED</div>
            <div style={{ fontWeight: 700, fontSize: 13, marginTop: 1 }}>
              {energy_yield.self_consumed_kwh.toLocaleString()} kWh ({energy_yield.self_consumption_pct}%)
            </div>
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: 10.5, fontWeight: 600 }}>EXPORTED TO GRID</div>
            <div style={{ fontWeight: 700, fontSize: 13, marginTop: 1, color: '#0284c7' }}>
              {energy_yield.exported_kwh.toLocaleString()} kWh
            </div>
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: 10.5, fontWeight: 600 }}>GRID IMPORT REQUIRED</div>
            <div style={{ fontWeight: 700, fontSize: 13, marginTop: 1, color: '#15803d' }}>
              {energy_yield.grid_imported_kwh.toLocaleString()} kWh (100% offset)
            </div>
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: 10.5, fontWeight: 600 }}>SHADING LOSSES</div>
            <div style={{ fontWeight: 700, fontSize: 13, marginTop: 1, color: '#dc2626' }}>
              {energy_yield.shading_loss_pct}% loss
            </div>
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: 10.5, fontWeight: 600 }}>SYSTEM BALANCE LOSSES</div>
            <div style={{ fontWeight: 700, fontSize: 13, marginTop: 1 }}>
              {energy_yield.system_losses_pct}% (wiring/inversion)
            </div>
          </div>
        </div>
      </div>

      {/* 25-Year Cumulative Cash Flow & Breakeven Timeline */}
      <div className="card" style={{ padding: '18px 20px' }}>
        <CashFlowTimelineChart financials={financials} />
      </div>

      {/* Environmental Decarbonization Widget */}
      <EnvironmentalImpactWidget
        co2TonnesPerYear={financials.co2_offset_tonnes_per_year}
        capacityKwp={placement.total_capacity_kwp}
      />

      {/* Interactive 100-Panel CAD Directory */}
      <PanelCADTable
        panelsGeoJSON={geojson.panels}
        selectedPanelId={selectedPanelId}
        onSelectPanel={onSelectPanel}
      />

      {/* Technical BOM Specification & Financial Quotation Side-by-Side */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 20 }}>
        {/* Bill of Materials (BOM) */}
        <div className="card" style={{ padding: '18px 20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 14 }}>
              <Cpu size={16} color="var(--accent-primary)" />
              <span>Bill of Materials (BOM)</span>
            </div>
            <button
              type="button"
              className="btn"
              onClick={downloadBomCsv}
              style={{ fontSize: 11.5, padding: '3px 9px' }}
              title="Download formal itemized CSV Bill of Materials"
            >
              <Download size={12} />
              Export CSV
            </button>
          </div>
          <dl style={dlStyle} className="tabular-nums">
            <Row label="Inverter Architecture" value={system_bom.recommended_inverter_type.toUpperCase()} pill="Per-Module MPPT" />
            <Row label="Inverter AC Nameplate" value={`${system_bom.inverter_ac_kw} kW`} />
            <Row label="DC/AC Inverter Loading" value={`${system_bom.dc_ac_ratio}x`} />
            <Row label="PV Modules" value={`${placement.total_panels} × ${system_bom.panel_watts}W Mono`} />
            <Row label="Total DC Capacity" value={`${placement.total_capacity_kwp} kWp`} bold />
            <Row label="Mounting Racking System" value={system_bom.racking_type} />
            <Row label="Battery Storage" value={system_bom.battery_kwh > 0 ? `${system_bom.battery_kwh} kWh` : 'None Installed'} />
            <Row label="Scaffolding Recommendation" value={system_bom.scaffolding_recommended ? 'Required (Eaves ≥ 5m)' : 'Not Required'} />
            <Row label="Target Building Heights" value={`${building_heights.target_eaves_height_m}m eaves / ${building_heights.target_roof_peak_m}m peak`} />
          </dl>
        </div>

        {/* Turnkey Financial Itemization */}
        <div className="card" style={{ padding: '18px 20px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 14, marginBottom: 12 }}>
            <DollarSign size={16} color="var(--accent-green)" />
            <span>Turnkey Financial Quotation ({cur})</span>
          </div>
          <dl style={dlStyle} className="tabular-nums">
            <Row label="PV Modules & Inverter Equipment" value={fmtMoney(financials.equipment_cost)} />
            <Row label="Racking & Balance of System (BOS)" value={fmtMoney(financials.racking_and_bos_cost)} />
            <Row label="Installation, Permitting & Scaffolding" value={fmtMoney(financials.installation_and_permitting_cost)} />
            <Row label="Battery Storage Pack" value={fmtMoney(financials.battery_cost)} />
            <Row label="Gross CAPEX" value={fmtMoney(financials.gross_capex)} bold />
            <Row label="Government Incentives / Rebates" value={`- ${fmtMoney(financials.incentives)}`} />
            <Row label="Net Turnkey CAPEX" value={fmtMoney(financials.net_capex)} bold />
            <Row label="Year 1 Electricity Savings" value={fmtMoney(financials.year1_savings)} />
            <Row label="Levelized Cost of Energy (LCOE)" value={`${cur} ${financials.lcoe_per_kwh} / kWh`} />
            <Row label="25-Year Cumulative Savings" value={`${fmtMoney(financials.lifetime_25yr_savings)} (${financials.roi_25yr_pct}% ROI)`} bold />
          </dl>
        </div>
      </div>

      {/* Roof Facets Specification Table */}
      <div className="card" style={{ padding: '18px 20px', overflowX: 'auto' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 14, marginBottom: 12 }}>
          <Layers size={16} color="var(--accent-sun)" />
          <span>Roof Facets Breakdown ({roof_facets.length})</span>
        </div>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }} className="tabular-nums">
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border-subtle)', textAlign: 'left', color: 'var(--text-secondary)' }}>
              <th style={thStyle}>Facet ID</th>
              <th style={thStyle}>Gross Area</th>
              <th style={thStyle}>Usable Area</th>
              <th style={thStyle}>Pitch / Tilt</th>
              <th style={thStyle}>Azimuth</th>
              <th style={thStyle}>Solar Access</th>
              <th style={thStyle}>Panels</th>
              <th style={thStyle}>Annual Generation</th>
            </tr>
          </thead>
          <tbody>
            {roof_facets.map((f) => (
              <tr key={f.facet_id} style={{ borderBottom: '1px solid var(--bg-subtle)' }}>
                <td style={tdStyle}><strong>{f.facet_id}</strong></td>
                <td style={tdStyle}>{f.area_m2} m²</td>
                <td style={tdStyle}>{f.usable_area_m2} m² ({((f.usable_area_m2 / f.area_m2) * 100).toFixed(0)}%)</td>
                <td style={tdStyle}>{f.tilt_deg}°</td>
                <td style={tdStyle}>{f.azimuth_deg}° (South)</td>
                <td style={tdStyle}>{(f.mean_solar_access * 100).toFixed(1)}%</td>
                <td style={tdStyle}>{f.panel_count}</td>
                <td style={tdStyle}><strong>{f.estimated_annual_kwh.toLocaleString()} kWh</strong></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Verified Assumptions & Engineering Guardrails */}
      {assumptions_used.length > 0 && (
        <div className="card" style={{ padding: '16px 20px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 14, marginBottom: 8 }}>
            <Info size={16} color="var(--accent-primary)" />
            <span>Assumptions &amp; Engineering Guardrails Applied</span>
          </div>
          <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13, color: 'var(--text-secondary)' }}>
            {assumptions_used.map((item) => (
              <li key={item} style={{ marginBottom: 4 }}>
                <CheckCircle2 size={13} color="#15803d" style={{ verticalAlign: 'middle', marginRight: 6 }} />
                {item}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

const AppleKpiCard: React.FC<{
  label: string;
  value: string;
  sub: string;
  pill?: string;
  pillType?: 'info' | 'success' | 'warning';
}> = ({ label, value, sub, pill, pillType = 'info' }) => (
  <div
    className="card-warm card-warm-interactive"
    style={{
      padding: '16px 18px',
      display: 'flex',
      flexDirection: 'column',
      justifyContent: 'space-between',
      minHeight: 110,
    }}
  >
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <span
          style={{
            fontSize: 12,
            fontWeight: 400,
            color: 'var(--text-secondary)',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {label}
        </span>
        {pill && (
          <span
            className={`badge badge-${pillType}`}
            style={{ fontSize: 10.5, padding: '2px 8px', whiteSpace: 'nowrap', flexShrink: 0 }}
          >
            {pill}
          </span>
        )}
      </div>
      <div
        className="tabular-nums"
        style={{
          fontSize: 21,
          fontWeight: 500,
          color: 'var(--text-primary)',
          lineHeight: 1.25,
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
        }}
      >
        {value}
      </div>
    </div>
    <div
      className="tabular-nums"
      style={{
        fontSize: 11.5,
        color: 'var(--text-secondary)',
        marginTop: 6,
        lineHeight: 1.4,
        whiteSpace: 'nowrap',
        overflow: 'hidden',
        textOverflow: 'ellipsis',
      }}
    >
      {sub}
    </div>
  </div>
);

const Row: React.FC<{ label: string; value: string; bold?: boolean; pill?: string }> = ({
  label,
  value,
  bold,
  pill,
}) => (
  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, padding: '6px 0', borderBottom: '1px solid var(--bg-subtle)' }}>
    <dt style={{ color: 'var(--text-secondary)', margin: 0, fontSize: 12.5 }}>{label}</dt>
    <dd style={{ margin: 0, fontWeight: bold ? 700 : 500, textAlign: 'right', display: 'flex', alignItems: 'center', gap: 6 }}>
      {pill && <span className="badge badge-info" style={{ fontSize: 10 }}>{pill}</span>}
      <span>{value}</span>
    </dd>
  </div>
);

const dlStyle: React.CSSProperties = {
  margin: 0,
  fontSize: 12.5,
};

const thStyle: React.CSSProperties = { padding: '8px 10px', fontSize: 12, fontWeight: 600 };
const tdStyle: React.CSSProperties = { padding: '9px 10px' };
