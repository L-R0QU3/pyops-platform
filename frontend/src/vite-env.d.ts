/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL pública del backend en producción (sin /api/v1). Vacía en desarrollo: se usa el proxy de Vite. */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
