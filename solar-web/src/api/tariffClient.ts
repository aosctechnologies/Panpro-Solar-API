import type { ApiResponse } from '../types/solar';
import type { AuTariffLookupData, CustomerType } from '../types/tariff';
import { getApiBaseUrl, assertApiConfigured } from './config';

const API_BASE_URL = getApiBaseUrl();

export interface AuTariffLookupParams {
  state?: string;
  postcode?: string;
  city?: string;
  lat?: number;
  lon?: number;
  customerType?: CustomerType;
  limit?: number;
}

export async function fetchAuTariffs(
  params: AuTariffLookupParams,
  signal?: AbortSignal,
): Promise<AuTariffLookupData> {
  assertApiConfigured(API_BASE_URL);
  const qs = new URLSearchParams();
  if (params.state) qs.set('state', params.state);
  if (params.postcode) qs.set('postcode', params.postcode);
  if (params.city) qs.set('city', params.city);
  if (params.lat !== undefined && Number.isFinite(params.lat)) qs.set('lat', String(params.lat));
  if (params.lon !== undefined && Number.isFinite(params.lon)) qs.set('lon', String(params.lon));
  if (params.customerType) qs.set('customer_type', params.customerType);
  if (params.limit) qs.set('limit', String(params.limit));

  const resp = await fetch(`${API_BASE_URL}/v1/tariffs/au/lookup?${qs.toString()}`, { signal });
  const payload = (await resp.json()) as ApiResponse<AuTariffLookupData>;
  if (!resp.ok || !payload.success || !payload.data) {
    throw new Error(payload.error?.message ?? `Tariff lookup failed (${resp.status})`);
  }
  return payload.data;
}
