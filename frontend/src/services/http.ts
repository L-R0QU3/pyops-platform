const TOKEN_KEY = "pyops.token";

/**
 * Origen de la API.
 * - Desarrollo / Docker: vacío → rutas relativas (/api/v1/...) que el proxy de Vite reenvía al backend.
 * - Producción (Vercel): VITE_API_URL=https://tu-api.onrender.com, fijado al compilar.
 */
export const API_BASE = (import.meta.env.VITE_API_URL ?? "").trim().replace(/\/+$/, "");

// El token vive en sessionStorage (se borra al cerrar la pestaña). Ver docs/SECURITY.md.
export const tokenStore = {
  get(): string | null {
    try {
      return sessionStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(token: string) {
    try {
      sessionStorage.setItem(TOKEN_KEY, token);
    } catch {
      /* almacenamiento no disponible: la sesión durará solo en memoria de la app */
    }
  },
  clear() {
    try {
      sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      /* noop */
    }
  },
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

function extractMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg.replace(/^Value error, /, "");
  }
  return `La API respondió ${status}`;
}

export async function apiFetch<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const token = tokenStore.get();
  const finalHeaders = new Headers(headers);
  if (json !== undefined) finalHeaders.set("Content-Type", "application/json");
  if (token) finalHeaders.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    ...rest,
    headers: finalHeaders,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });

  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* respuesta sin JSON */
    }
    // Sesión expirada o revocada: se cierra la sesión local. (El login fallido no tiene token previo.)
    if (res.status === 401 && token && onUnauthorized) onUnauthorized();
    throw new ApiError(res.status, extractMessage(body, res.status));
  }
  if (res.status === 204) return undefined as T; // DELETE sin contenido
  return res.json() as Promise<T>;
}
