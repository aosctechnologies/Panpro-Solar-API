/**
 * Resolves the backend API base URL with environment variable priority
 * and secure fallback rules for development vs remote production.
 */
export function getApiBaseUrl(): string {
  const envUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, '');
  if (envUrl) {
    return envUrl;
  }

  // During local development (localhost / 127.0.0.1), fall back to local FastAPI daemon
  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname;
    if (hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '') {
      return 'http://127.0.0.1:8000';
    }
  }

  return '';
}

export function assertApiConfigured(baseUrl: string): void {
  if (!baseUrl && typeof window !== 'undefined') {
    const hostname = window.location.hostname;
    if (hostname !== 'localhost' && hostname !== '127.0.0.1' && hostname !== '') {
      throw new Error(
        'Backend API URL is not configured. Please ensure VITE_API_BASE_URL is set in the build environment.',
      );
    }
  }
}
