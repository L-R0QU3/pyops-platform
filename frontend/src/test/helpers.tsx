import { render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import App from "../App";
import { AuthProvider } from "../features/auth/AuthContext";
import { ThemeProvider } from "../features/theme/ThemeContext";
import type { Asset } from "../services/assets";
import type { AuditEntry } from "../services/audit";
import type { AutomationRun, AutomationTask, TaskType } from "../services/automations";
import type { Alert, HistoryEntry, IncidentEvent } from "../services/incidents";
import type { CheckResult, Monitor } from "../services/monitors";
import type { User } from "../services/auth";
import type { DashboardSummary } from "../services/dashboard";

export const admin: User = { id: 1, email: "admin@example.com", full_name: "Ana Admin", role: "admin", is_active: true };
export const viewer: User = { id: 2, email: "v@example.com", full_name: "Vic Consulta", role: "viewer", is_active: true };

export const emptySummary: DashboardSummary = {
  generated_at: "2026-11-16T12:00:00Z",
  window_hours: 24,
  totals: {
    assets: 0, monitors: 0, monitors_disabled: 0, monitors_online: 0, monitors_offline: 0,
    monitors_warning: 0, monitors_unknown: 0, checks_total: 0, checks_24h: 0, incidents_24h: 0, alerts_unread: 0,
  },
  availability_percent: null,
  availability_series: Array.from({ length: 24 }, (_, i) => ({
    hour: `2026-11-15T${String(12 + (i % 12)).padStart(2, "0")}:00:00Z`, checks: 0, availability_percent: null,
  })),
  recent_events: [],
  latest_checks: [],
  monitors: [],
};

export function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Handler = (init?: RequestInit, params?: URLSearchParams) => Response;

/** Simula la API: las rutas se indican como "METHOD /ruta" (sin el prefijo /api/v1). */
export function mockApi(routes: Record<string, Handler>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const [path, query = ""] = String(input).replace("/api/v1", "").split("?");
    const key = `${init?.method ?? "GET"} ${path}`;
    const handler = routes[key] ?? (key === "GET /alerts/unread-count" ? () => json({ unread: 0 }) : undefined);
    if (!handler) throw new Error(`Petición no simulada: ${key}`);
    return handler(init, new URLSearchParams(query));
  });
}

export function renderApp(path = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={[path]}>
            <App />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

export const mkAsset = (over: Partial<Asset> = {}): Asset => ({
  id: 1, name: "Laptop Ventas", inventory_code: "INV-001", asset_type: "Laptop", manufacturer: null, model: null,
  serial_number: null, ip_address: null, operating_system: null, location: "Oficina 1", responsible: "María Pérez",
  status: "active", acquisition_date: null, warranty_until: null, notes: null, is_archived: false, created_by: 5,
  created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T10:00:00Z", ...over,
});

export const mkMonitor = (over: Partial<Monitor> = {}): Monitor => ({
  id: 1, name: "Sitio principal", check_type: "https", target: "https://example.com/salud", port: null, interval_seconds: 60,
  timeout_seconds: 10, warning_threshold_ms: null, current_status: "ONLINE", last_checked_at: "2026-11-16T11:59:00Z",
  next_check_at: "2026-11-16T12:00:00Z", is_enabled: true, is_archived: false, asset_id: null, asset_name: null,
  created_by: 5, created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T10:00:00Z", ...over,
});

export const mkResult = (over: Partial<CheckResult> = {}): CheckResult => ({
  id: 1, monitor_id: 1, status: "ONLINE", http_status: 200, response_time_ms: 123.4, duration_ms: 150.2, error_message: null,
  details: null, checked_at: "2026-11-16T11:59:00Z", ...over,
});

export const mkEvent = (over: Partial<IncidentEvent> = {}): IncidentEvent => ({
  id: 1, monitor_id: 1, monitor_name: "Sitio principal", event_type: "WENT_OFFLINE", previous_status: "ONLINE", new_status: "OFFLINE",
  message: "Sitio principal está fuera de servicio (antes: ONLINE) (Connection refused)", created_at: "2026-11-16T11:00:00Z", ...over,
});

export const mkAlert = (over: Partial<Alert> = {}): Alert => ({
  id: 1, monitor_id: 1, monitor_name: "Sitio principal", event_id: 1, severity: "CRITICAL", title: "Sitio principal: fuera de servicio",
  description: "Sitio principal está fuera de servicio (antes: ONLINE)", is_read: false, created_at: "2026-11-16T11:00:00Z", ...over,
});

export const mkHistory = (over: Partial<HistoryEntry> = {}): HistoryEntry => ({
  id: 1, monitor_id: 1, monitor_name: "Sitio principal", status: "ONLINE", http_status: 200, response_time_ms: 123.4, duration_ms: 150.2,
  error_message: null, checked_at: "2026-11-16T11:59:00Z", ...over,
});

export const taskTypes: TaskType[] = [
  { task_type: "run_due_checks", label: "Comprobación programada de monitores", description: "Mueve todo el monitoreo.", singleton: true,
    default_frequency: 10, min_frequency: 5, max_frequency: 3600, fields: [], default_config: {} },
  { task_type: "cleanup_old_results", label: "Limpieza de registros antiguos", description: "Elimina registros antiguos.", singleton: false,
    default_frequency: 86400, min_frequency: 3600, max_frequency: 2592000,
    fields: [
      { key: "check_results_days", label: "Conservar resultados de comprobación (días)", kind: "int", default: 90, min: 7, max: 3650, help: "" },
      { key: "events_days", label: "Conservar eventos y alertas leídas (días)", kind: "int", default: 365, min: 30, max: 3650, help: "" },
      { key: "runs_days", label: "Conservar ejecuciones de tareas (días)", kind: "int", default: 90, min: 7, max: 3650, help: "" },
    ],
    default_config: { check_results_days: 90, events_days: 365, runs_days: 90 } },
  { task_type: "availability_summary", label: "Resumen de disponibilidad", description: "Publica un resumen.", singleton: false,
    default_frequency: 86400, min_frequency: 3600, max_frequency: 2592000,
    fields: [
      { key: "window_hours", label: "Ventana de análisis (horas)", kind: "int", default: 24, min: 1, max: 720, help: "" },
      { key: "create_alert", label: "Publicar el resumen como alerta informativa", kind: "bool", default: true, min: null, max: null, help: "" },
    ],
    default_config: { window_hours: 24, create_alert: true } },
];

const base = { description: null, is_running: false, last_run_at: null, next_run_at: "2026-11-17T12:00:00Z", last_result: null, last_message: null,
  created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T10:00:00Z" } as const;

export const mkTask = (over: Partial<AutomationTask> = {}): AutomationTask => ({
  ...base, id: 3, name: "Resumen diario de disponibilidad", task_type: "availability_summary", task_type_label: "Resumen de disponibilidad",
  frequency_seconds: 86400, frequency_min: 3600, frequency_max: 2592000, is_enabled: true, config: { window_hours: 24, create_alert: true },
  can_delete: true, last_run_at: "2026-11-16T12:00:00Z", last_result: "OK", last_message: "Disponibilidad global 99 % en las últimas 24 h", ...over,
});

export const checksTask = mkTask({ id: 1, name: "Comprobación programada de monitores", task_type: "run_due_checks", task_type_label: "Comprobación programada de monitores",
  frequency_seconds: 10, frequency_min: 5, frequency_max: 3600, config: {}, can_delete: false, last_message: "Ejecutó 2 comprobación(es) de monitores" });
export const cleanupTask = mkTask({ id: 2, name: "Limpieza de registros antiguos", task_type: "cleanup_old_results", task_type_label: "Limpieza de registros antiguos",
  is_enabled: false, next_run_at: null, config: { check_results_days: 90, events_days: 365, runs_days: 90 }, last_run_at: null, last_result: null, last_message: null });
export const summaryTask = mkTask();

export const mkRun = (over: Partial<AutomationRun> = {}): AutomationRun => ({
  id: 1, task_id: 3, task_name: "Resumen diario de disponibilidad", task_type: "availability_summary", trigger: "schedule", triggered_by: null,
  triggered_by_name: null, status: "OK", message: "Disponibilidad global 99 % en las últimas 24 h", details: null,
  started_at: "2026-11-16T12:00:00Z", finished_at: "2026-11-16T12:00:01Z", duration_ms: 120.4, ...over,
});

export const mkAudit = (over: Partial<AuditEntry> = {}): AuditEntry => ({
  id: 1, created_at: "2026-11-16T12:00:00Z", user_id: 1, user_name: "Ana Admin", user_email: "admin@example.com", action: "asset_created",
  action_label: "Activo creado", entity_type: "asset", entity_id: "12", details: { name: "PC-1", inventory_code: "PC-1" }, ...over,
});
