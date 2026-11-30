import type {
  AddressSuggestion,
  ApiResponse,
  QuoteRequest,
  QuoteResponseData,
  UploadDsmResponseData,
} from '../types/solar';
import { getApiBaseUrl, assertApiConfigured } from './config';

const API_BASE_URL = getApiBaseUrl();

export class SolarApiError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = 'SolarApiError';
    this.code = code;
  }
}

export async function uploadDsmGeoTiff(
  file: File,
  signal?: AbortSignal,
): Promise<UploadDsmResponseData> {
  assertApiConfigured(API_BASE_URL);
  const form = new FormData();
  form.append('file', file);

  const resp = await fetch(`${API_BASE_URL}/v1/solar/upload-dsm`, {
    method: 'POST',
    body: form,
    signal,
  });

  const payload = (await resp.json()) as ApiResponse<UploadDsmResponseData>;
  if (!resp.ok || !payload.success || !payload.data) {
    throw new SolarApiError(
      payload.error?.code ?? 'UPLOAD_FAILED',
      payload.error?.message ?? `Upload failed with status ${resp.status}`,
    );
  }
  return payload.data;
}

export async function fetchSolarQuote(
  req: QuoteRequest,
  signal?: AbortSignal,
): Promise<QuoteResponseData> {
  assertApiConfigured(API_BASE_URL);
  const resp = await fetch(`${API_BASE_URL}/v1/solar/quote`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  });

  const payload = (await resp.json()) as ApiResponse<QuoteResponseData>;
  if (!resp.ok || !payload.success || !payload.data) {
    throw new SolarApiError(
      payload.error?.code ?? 'QUOTE_FAILED',
      payload.error?.message ?? `Quote request failed with status ${resp.status}`,
    );
  }
  return payload.data;
}

export async function fetch3dMeshGlb(
  req: QuoteRequest,
  signal?: AbortSignal,
): Promise<ArrayBuffer> {
  assertApiConfigured(API_BASE_URL);
  const resp = await fetch(`${API_BASE_URL}/v1/solar/mesh.glb`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  });

  if (!resp.ok) {
    throw new SolarApiError('MESH_FAILED', `3D mesh request failed with status ${resp.status}`);
  }
  return resp.arrayBuffer();
}

export async function fetchAddressSuggestions(
  query: string,
  opts?: { countryCode?: string; state?: string; city?: string },
  signal?: AbortSignal,
): Promise<AddressSuggestion[]> {
  const params = new URLSearchParams({ q: query, limit: '5' });
  if (opts?.countryCode) params.set('country_code', opts.countryCode);
  if (opts?.state) params.set('state', opts.state);
  if (opts?.city) params.set('city', opts.city);

  const resp = await fetch(`${API_BASE_URL}/v1/solar/autocomplete?${params.toString()}`, {
    signal,
  });
  if (!resp.ok) return [];
  const payload = (await resp.json()) as ApiResponse<AddressSuggestion[]>;
  return payload.success && Array.isArray(payload.data) ? payload.data : [];
}
