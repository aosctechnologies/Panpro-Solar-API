import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { AuTariffControl } from './AuTariffControl';
import * as tariffClient from '../api/tariffClient';
import { inputStyle, labelStyle } from '../styles/formStyles';
import type { AuTariffLookupData } from '../types/tariff';

const MOCK_WA_LOOKUP: AuTariffLookupData = {
  state: 'WA',
  postcode: '6000',
  resolved_from: 'postcode',
  distributors: ['Western Power (SWIS)'],
  median_import_rate_aud_kwh: 0.3326,
  median_feed_in_tariff_aud_kwh: 0.0557,
  median_daily_supply_charge_aud: 1.1924,
  plan_count: 2,
  plans: [
    {
      brand: 'synergy',
      brand_name: 'Synergy',
      plan_id: 'WA-A1-DEBS',
      display_name: 'Home Plan (A1) — DEBS Solar Buyback',
      state: 'WA',
      distributors: ['Western Power (SWIS)'],
      customer_type: 'RESIDENTIAL',
      tariff_type: 'REGULATED',
      import_rate_aud_kwh: 0.3326,
      feed_in_tariff_aud_kwh: 0.04,
      daily_supply_charge_aud: 1.1924,
      gst_included: true,
      source: 'wa_synergy_regulated',
    },
    {
      brand: 'synergy',
      brand_name: 'Synergy',
      plan_id: 'WA-A1-REBS',
      display_name: 'Home Plan (A1) — Legacy REBS Export',
      state: 'WA',
      distributors: ['Western Power (SWIS)'],
      customer_type: 'RESIDENTIAL',
      tariff_type: 'REGULATED',
      import_rate_aud_kwh: 0.3326,
      feed_in_tariff_aud_kwh: 0.0714,
      daily_supply_charge_aud: 1.1924,
      gst_included: true,
      source: 'wa_synergy_regulated',
    },
  ],
  cache_status: 'refreshed',
  notes: ['WA uses state-regulated Uniform Tariff pricing (Synergy).'],
};

describe('AuTariffControl', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('fetches live tariffs for any AU state (e.g. WA) and updates rate on plan switch', async () => {
    vi.spyOn(tariffClient, 'fetchAuTariffs').mockResolvedValue(MOCK_WA_LOOKUP);
    const onApply = vi.fn();

    render(
      <AuTariffControl
        active={true}
        state="WA"
        postcode="6000"
        onApplyTariff={onApply}
        inputStyle={inputStyle}
        labelStyle={labelStyle}
      />,
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/Utility Plan/i)).toBeTruthy();
    });

    expect(onApply).toHaveBeenCalledWith(
      expect.objectContaining({
        electricityRate: '0.3326',
        feedInTariff: '0.0557',
        planId: 'AU-WA-MEDIAN',
      }),
    );

    const select = screen.getByLabelText(/Utility Plan/i) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: 'synergy:WA-A1-DEBS' } });

    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({
        electricityRate: '0.3326',
        feedInTariff: '0.0400',
        planId: 'WA-A1-DEBS',
      }),
    );
  });

  it('shows non-blocking error banner when upstream fails', async () => {
    vi.spyOn(tariffClient, 'fetchAuTariffs').mockRejectedValue(new Error('Gateway timeout'));
    const onApply = vi.fn();

    render(
      <AuTariffControl
        active={true}
        state="NT"
        onApplyTariff={onApply}
        inputStyle={inputStyle}
        labelStyle={labelStyle}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/Live tariff feed unavailable/i)).toBeTruthy();
    });
  });
});
