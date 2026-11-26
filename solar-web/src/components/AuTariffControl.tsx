import React, { useEffect, useState } from 'react';
import { RefreshCw, Zap } from 'lucide-react';
import { fetchAuTariffs } from '../api/tariffClient';
import type { AuTariffLookupData } from '../types/tariff';

export interface AppliedTariffSelection {
  electricityRate: string;
  feedInTariff: string;
  dailySupplyCharge?: number;
  planId: string;
  sourceLabel: string;
}

interface AuTariffControlProps {
  active: boolean;
  state?: string;
  city?: string;
  postcode?: string | null;
  lat?: number;
  lon?: number;
  onApplyTariff: (selection: AppliedTariffSelection) => void;
  inputStyle: React.CSSProperties;
  labelStyle: React.CSSProperties;
}

export const AuTariffControl: React.FC<AuTariffControlProps> = ({
  active,
  state,
  city,
  postcode,
  lat,
  lon,
  onApplyTariff,
  inputStyle,
  labelStyle,
}) => {
  const [data, setData] = useState<AuTariffLookupData | null>(null);
  const [selectedPlanKey, setSelectedPlanKey] = useState<string>('MEDIAN');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const hasQueryTarget = Boolean(
    active &&
      ((state && state.trim()) ||
        (postcode && postcode.trim().length === 4) ||
        (lat !== undefined && lon !== undefined && Number.isFinite(lat) && Number.isFinite(lon))),
  );

  useEffect(() => {
    if (!hasQueryTarget) {
      setData(null);
      setError(null);
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchAuTariffs(
          {
            state: state?.trim() || undefined,
            postcode: postcode?.trim() || undefined,
            city: city?.trim() || undefined,
            lat,
            lon,
          },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setData(res);
        setSelectedPlanKey('MEDIAN');
        onApplyTariff({
          electricityRate: res.median_import_rate_aud_kwh.toFixed(4),
          feedInTariff: res.median_feed_in_tariff_aud_kwh.toFixed(4),
          dailySupplyCharge: res.median_daily_supply_charge_aud ?? undefined,
          planId: `AU-${res.state}-MEDIAN`,
          sourceLabel: `${res.state} Live Market Median (${res.distributors.join(', ') || res.state})`,
        });
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to fetch live AU tariffs');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 350);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [hasQueryTarget, state, city, postcode, lat, lon, reloadTick]);

  function handlePlanSelect(value: string) {
    setSelectedPlanKey(value);
    if (!data) return;

    if (value === 'MEDIAN') {
      onApplyTariff({
        electricityRate: data.median_import_rate_aud_kwh.toFixed(4),
        feedInTariff: data.median_feed_in_tariff_aud_kwh.toFixed(4),
        dailySupplyCharge: data.median_daily_supply_charge_aud ?? undefined,
        planId: `AU-${data.state}-MEDIAN`,
        sourceLabel: `${data.state} Live Market Median (${data.distributors.join(', ') || data.state})`,
      });
      return;
    }

    const plan = data.plans.find((p) => `${p.brand}:${p.plan_id}` === value);
    if (!plan) return;
    onApplyTariff({
      electricityRate: plan.import_rate_aud_kwh.toFixed(4),
      feedInTariff: plan.feed_in_tariff_aud_kwh.toFixed(4),
      dailySupplyCharge: plan.daily_supply_charge_aud ?? undefined,
      planId: plan.plan_id,
      sourceLabel: `${plan.brand_name} — ${plan.display_name}`,
    });
  }

  if (!hasQueryTarget) return null;

  return (
    <div
      style={{
        gridColumn: '1 / -1',
        padding: '10px 12px',
        borderRadius: 'var(--radius-sm)',
        background: 'var(--bg-subtle)',
        border: '1px solid var(--border-subtle)',
        display: 'flex',
        flexDirection: 'column',
        gap: 6,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 500, color: 'var(--text-primary)' }}>
          <Zap size={13} color="var(--color-olive)" />
          Live AU Tariff Feed
          {data && (
            <span className="badge badge-success" style={{ padding: '2px 8px', fontSize: 11 }}>
              {data.state}
              {data.postcode ? ` · ${data.postcode}` : ''}
            </span>
          )}
        </span>
        <button
          type="button"
          onClick={() => setReloadTick((t) => t + 1)}
          disabled={loading}
          title="Refresh live utility tariffs"
          style={{
            border: 'none',
            background: 'transparent',
            color: 'var(--text-secondary)',
            cursor: loading ? 'wait' : 'pointer',
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            fontSize: 11,
            padding: '2px 4px',
          }}
        >
          <RefreshCw size={12} />
          {loading ? 'Syncing...' : 'Refresh'}
        </button>
      </div>

      {error && (
        <div style={{ fontSize: 11.5, color: '#9c4c4c' }}>
          Live tariff feed unavailable ({error}). Using manual rates below.
        </div>
      )}

      {data && !error && (
        <>
          <div>
            <label htmlFor="q-au-plan" style={labelStyle}>
              Utility Plan ({data.distributors[0] ?? data.state})
            </label>
            <select
              id="q-au-plan"
              value={selectedPlanKey}
              onChange={(e) => handlePlanSelect(e.target.value)}
              style={{ ...inputStyle, height: 38, fontSize: 12.5 }}
            >
              <option value="MEDIAN">
                Local Market Median ({data.plan_count} live plans · {data.median_import_rate_aud_kwh.toFixed(3)} /kWh · FiT {data.median_feed_in_tariff_aud_kwh.toFixed(3)})
              </option>
              {data.plans.map((p) => (
                <option key={`${p.brand}:${p.plan_id}`} value={`${p.brand}:${p.plan_id}`}>
                  {p.brand_name}: {p.display_name} ({p.import_rate_aud_kwh.toFixed(3)} / FiT {p.feed_in_tariff_aud_kwh.toFixed(3)})
                </option>
              ))}
            </select>
          </div>
          {data.notes.length > 0 && (
            <div style={{ fontSize: 11, color: 'var(--text-secondary)', lineHeight: 1.4 }}>
              {data.notes[0]}
            </div>
          )}
        </>
      )}
    </div>
  );
};
