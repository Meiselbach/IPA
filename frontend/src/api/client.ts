import createClient, { type Middleware } from 'openapi-fetch';
import type { components, paths } from './schema';

export type Schemas = components['schemas'];

/** Error returned by the API: `code` is stable and translated by the UI (see i18n errors.*). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly params: Record<string, unknown>;

  constructor(status: number, code: string, message: string, params: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.params = params;
  }
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

export function readCsrfToken(): string {
  const match = document.cookie.split('; ').find((c) => c.startsWith('ipa_csrftoken='));
  return match ? decodeURIComponent(match.split('=')[1] ?? '') : '';
}

const csrfMiddleware: Middleware = {
  onRequest({ request }) {
    if (UNSAFE.has(request.method)) {
      request.headers.set('X-CSRFToken', readCsrfToken());
    }
    return request;
  },
};

type UnauthorizedListener = () => void;
const unauthorizedListeners = new Set<UnauthorizedListener>();
export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListeners.add(listener);
  return () => unauthorizedListeners.delete(listener);
}

const authMiddleware: Middleware = {
  onResponse({ response, request }) {
    // /auth/me and /auth/login report 401 as a normal answer ("not signed in").
    const own = request.url.includes('/auth/login') || request.url.includes('/auth/me');
    if (response.status === 401 && !own) {
      unauthorizedListeners.forEach((listener) => listener());
    }
    return response;
  },
};

export const api = createClient<paths>({ baseUrl: '', credentials: 'same-origin' });
api.use(csrfMiddleware, authMiddleware);

interface ErrorShape {
  error?: { code?: string; message?: string; params?: Record<string, unknown> };
}

/** Unwrap an openapi-fetch result: return data or throw an ApiError. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok) {
    return result.data as T;
  }
  const body = (result.error ?? {}) as ErrorShape;
  throw new ApiError(
    result.response.status,
    body.error?.code ?? `http_${result.response.status}`,
    body.error?.message ?? result.response.statusText,
    body.error?.params ?? {},
  );
}

/** Make sure the CSRF cookie exists before the first state-changing request. */
export async function ensureCsrfCookie(): Promise<void> {
  if (!readCsrfToken()) {
    await api.GET('/api/v1/auth/csrf');
  }
}
