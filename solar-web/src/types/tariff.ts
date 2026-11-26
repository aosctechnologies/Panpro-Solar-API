export type AuStateCode = 'NSW' | 'VIC' | 'QLD' | 'SA' | 'WA' | 'TAS' | 'ACT' | 'NT';
export type CustomerType = 'RESIDENTIAL' | 'BUSINESS';

export interface TariffPlanSummary {
  brand: string;
  brand_name: string;
  plan_id: string;
  display_name: string;
  state: AuStateCode;
  distributors: string[];
  customer_type: CustomerType;
  tariff_type: 'SINGLE_RATE' | 'TIME_OF_USE' | 'DEMAND' | 'REGULATED';
  import_rate_aud_kwh: number;
  feed_in_tariff_aud_kwh: number;
  daily_supply_charge_aud?: number | null;
  gst_included: boolean;
  source: 'cdr_eme' | 'wa_synergy_regulated' | 'nt_jacana_regulated';
  last_updated?: string | null;
}

export interface AuTariffLookupData {
  state: AuStateCode;
  postcode?: string | null;
  resolved_from: 'postcode' | 'city_geocoded' | 'coords_geocoded' | 'state_fallback';
  distributors: string[];
  median_import_rate_aud_kwh: number;
  median_feed_in_tariff_aud_kwh: number;
  median_daily_supply_charge_aud?: number | null;
  plan_count: number;
  plans: TariffPlanSummary[];
  cache_status: 'hit' | 'refreshed' | 'stale_fallback';
  notes: string[];
}
