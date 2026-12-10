import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, emptySummary, json, mockApi, renderApp } from "../../test/helpers";
import type { DashboardSummary } from "../../services/dashboard";

const health = () => json({ status: "ok", database: "ok", environment: "test" });

const withData: DashboardSummary = {
  ...emptySummary,
  totals: {
    ...emptySummary.totals, assets: 3, monitors: 3, monitors_disabled: 1, monitors_online: 1, monitors_offline: 1,
    checks_total: 10, checks_24h: 6, incidents_24h: 2, alerts_unread: 4,
  },
  availability_percent: 83.33,
  availability_series: emptySummary.availability_series.map((p, i) => (i === 23 ? { ...p, checks: 6, availability_percent: 83.33 } : p)),
  monitors: [
    { id: 1, name: "Sitio web", check_type: "https", current_status: "ONLINE", is_enabled: true, last_checked_at: "2026-11-16T11:59:00Z" },
    { id: 2, name: "Base remota", check_type: "tcp", current_status: "OFFLINE", is_enabled: true, last_checked_at: null },
  ],
  recent_events: [
    { id: 1, monitor_id: 2, monitor_name: "Base remota", event_type: "WENT_OFFLINE", previous_status: "ONLINE", new_status: "OFFLINE", message: "Base remota dejó de responder", created_at: "2026-11-16T11:00:00Z" },
  ],
  latest_checks: [
    { id: 9, monitor_id: 1, monitor_name: "Sitio web", status: "ONLINE", http_status: 200, response_time_ms: 123.4, error_message: null, checked_at: "2026-11-16T11:59:00Z" },
  ],
};

function setup(summary: () => Response) {
  sessionStorage.setItem("pyops.token", "tok");
  mockApi({ "GET /auth/me": () => json(admin), "GET /health": health, "GET /dashboard/summary": summary });
  renderApp("/");
}
const stat = (label: string) => screen.getByTestId(`stat-${label}`);

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Dashboard", () => {
  it("sin datos muestra ceros, disponibilidad sin valor y estados vacíos (nada inventado)", async () => {
    setup(() => json(emptySummary));
    expect(await screen.findByText("No hay servicios monitoreados")).toBeInTheDocument();
    expect(stat("Equipos registrados")).toHaveTextContent("0");
    expect(stat("Disponibilidad (24 h)")).toHaveTextContent("—");
    expect(screen.getByText("Sin comprobaciones")).toBeInTheDocument();
    expect(screen.getByText("Sin eventos registrados")).toBeInTheDocument();
    expect(screen.getByText("Aún no se ha ejecutado ninguna comprobación")).toBeInTheDocument();
    expect(screen.getByText(/Aún no hay comprobaciones en las últimas 24 horas/)).toBeInTheDocument();
  });

  it("muestra los indicadores y listas que devuelve la API", async () => {
    setup(() => json(withData));
    expect(await screen.findByText("Base remota dejó de responder")).toBeInTheDocument();
    expect(stat("Equipos registrados")).toHaveTextContent("3");
    expect(stat("Servicios monitoreados")).toHaveTextContent("3");
    expect(screen.getByText("1 deshabilitados")).toBeInTheDocument();
    expect(stat("Servicios disponibles")).toHaveTextContent("1");
    expect(stat("Servicios fuera de servicio")).toHaveTextContent("1");
    expect(stat("Disponibilidad (24 h)")).toHaveTextContent("83,33 %");
    expect(stat("Comprobaciones (24 h)")).toHaveTextContent("6");
    expect(screen.getByText("10 en total")).toBeInTheDocument();
    expect(stat("Incidentes (24 h)")).toHaveTextContent("2");
    expect(stat("Alertas sin leer")).toHaveTextContent("4");
    const services = screen.getByRole("heading", { name: "Estado de los servicios" }).closest("section")!;
    expect(within(services).getByText("ONLINE")).toBeInTheDocument();
    expect(within(services).getByText("OFFLINE")).toBeInTheDocument();
    const checks = screen.getByRole("heading", { name: "Últimas comprobaciones" }).closest("section")!;
    expect(within(checks).getByText("200")).toBeInTheDocument();
    expect(within(checks).getByText("123 ms")).toBeInTheDocument();
    expect(screen.getByLabelText("Gráfico de disponibilidad por hora")).toBeInTheDocument();
  });

  it("muestra el error y permite reintentar", async () => {
    let calls = 0;
    setup(() => (++calls === 1 ? json({ detail: "Error interno" }, 500) : json(withData)));
    expect(await screen.findByText(/No se pudieron cargar los indicadores: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Base remota dejó de responder")).toBeInTheDocument();
    expect(calls).toBe(2);
  });
});
