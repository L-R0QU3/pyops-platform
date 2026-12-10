import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkAlert, mkMonitor, mockApi, renderApp, viewer } from "../../test/helpers";
import type { Alert } from "../../services/incidents";
import type { Page } from "../../services/monitors";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const page = (items: Alert[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 20) : 0): Page<Alert> => ({ items, total, page: pageNo, page_size: 20, pages });
const critical = mkAlert();
const info = mkAlert({ id: 2, severity: "INFO", title: "Sitio principal: recuperado", description: "Sitio principal volvió a estar disponible", is_read: true, event_id: 2 });
const warning = mkAlert({ id: 3, severity: "WARNING", monitor_id: 2, monitor_name: "Base de datos", title: "Base de datos: advertencia", description: "responde con problemas" });

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(opts: { user?: User; list?: (p: URLSearchParams) => Page<Alert>; extra?: Record<string, Handler> } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  const spy = mockApi({
    "GET /auth/me": () => json(opts.user ?? tech),
    "GET /alerts": (_, p) => { calls.push(p!); return json(opts.list ? opts.list(p!) : page([critical, info, warning])); },
    "GET /alerts/unread-count": () => json({ unread: 2 }),
    "GET /monitors": () => json({ items: [mkMonitor(), mkMonitor({ id: 2, name: "Base de datos" })], total: 2, page: 1, page_size: 100, pages: 1 }),
    ...opts.extra,
  });
  renderApp("/alerts");
  return { calls, spy };
}
const count = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) =>
  spy.mock.calls.filter(([u, i]) => String(u).includes(suffix) && (i?.method ?? "GET") === method).length;

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Alertas", () => {
  it("lista las alertas con severidad en texto y marca las no leídas", async () => {
    setup();
    expect(await screen.findByText("Sitio principal: fuera de servicio")).toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(within(items[0]).getByText("CRITICAL")).toBeInTheDocument();
    expect(within(items[0]).getByText("No leída")).toBeInTheDocument();
    expect(within(items[1]).getByText("INFO")).toBeInTheDocument();
    expect(within(items[1]).queryByText("No leída")).not.toBeInTheDocument(); // ya leída
    expect(within(items[2]).getByText("WARNING")).toBeInTheDocument();
    expect(within(items[2]).getByRole("link", { name: "Ver monitor" })).toHaveAttribute("href", "/monitors/2");
    expect(screen.getByText("Mostrando 1–3 de 3")).toBeInTheDocument();
  });

  it("un usuario de consulta solo puede ver", async () => {
    setup({ user: viewer });
    await screen.findByText("Sitio principal: fuera de servicio");
    expect(screen.queryByRole("button", { name: /Marcar/ })).not.toBeInTheDocument();
  });

  it("los filtros se envían a la API", async () => {
    const { calls } = setup();
    await screen.findByText("Sitio principal: fuera de servicio");
    await userEvent.selectOptions(screen.getByLabelText("Estado"), "unread");
    await vi.waitFor(() => expect(calls.at(-1)!.get("unread")).toBe("true"));
    await userEvent.selectOptions(screen.getByLabelText("Estado"), "read");
    await vi.waitFor(() => expect(calls.at(-1)!.get("unread")).toBe("false"));
    await userEvent.selectOptions(screen.getByLabelText("Severidad"), "CRITICAL");
    await vi.waitFor(() => expect(calls.at(-1)!.get("severity")).toBe("CRITICAL"));
    await userEvent.selectOptions(await screen.findByLabelText("Monitor"), "2");
    await vi.waitFor(() => expect(calls.at(-1)!.get("monitor_id")).toBe("2"));
    expect(calls.at(-1)!.get("page")).toBe("1");
  });

  it("marca una alerta como leída y refresca el contador", async () => {
    const { spy } = setup({ extra: { "PATCH /alerts/1": () => json({ ...critical, is_read: true }) } });
    await screen.findByText("Sitio principal: fuera de servicio");
    const before = count(spy, "GET", "/alerts/unread-count");
    await userEvent.click(screen.getByRole("button", { name: "Marcar como leída: Sitio principal: fuera de servicio" }));
    await vi.waitFor(() => {
      const c = spy.mock.calls.find(([u, i]) => String(u).endsWith("/alerts/1") && i?.method === "PATCH");
      expect(JSON.parse(String(c?.[1]?.body))).toEqual({ is_read: true });
    });
    await vi.waitFor(() => expect(count(spy, "GET", "/alerts/unread-count")).toBeGreaterThan(before));
  });

  it("permite volver a marcar como no leída", async () => {
    const { spy } = setup({ extra: { "PATCH /alerts/2": () => json({ ...info, is_read: false }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Marcar como no leída: Sitio principal: recuperado" }));
    await vi.waitFor(() => {
      const c = spy.mock.calls.find(([u, i]) => String(u).endsWith("/alerts/2") && i?.method === "PATCH");
      expect(JSON.parse(String(c?.[1]?.body))).toEqual({ is_read: false });
    });
  });

  it("marca todas como leídas y informa cuántas", async () => {
    const { spy } = setup({ extra: { "POST /alerts/mark-all-read": () => json({ updated: 2 }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Marcar todas como leídas" }));
    expect(await screen.findByText("2 alerta(s) marcada(s) como leída(s).")).toBeInTheDocument();
    expect(count(spy, "POST", "/alerts/mark-all-read")).toBe(1);
  });

  it("con filtros el botón se limita al filtro actual y lo envía", async () => {
    const { spy } = setup({ extra: { "POST /alerts/mark-all-read": () => json({ updated: 0 }) } });
    await screen.findByText("Sitio principal: fuera de servicio");
    await userEvent.selectOptions(screen.getByLabelText("Severidad"), "CRITICAL");
    await userEvent.click(await screen.findByRole("button", { name: "Marcar como leídas (filtro actual)" }));
    expect(await screen.findByText("No había alertas sin leer en ese filtro.")).toBeInTheDocument();
    const call = spy.mock.calls.find(([u, i]) => String(u).includes("/alerts/mark-all-read") && i?.method === "POST");
    expect(String(call?.[0])).toContain("severity=CRITICAL");
  });

  it("estados vacíos: sin alertas y sin resultados con filtros", async () => {
    setup({ list: (p) => (p.get("severity") ? page([]) : page([critical])) });
    await screen.findByText("Sitio principal: fuera de servicio");
    await userEvent.selectOptions(screen.getByLabelText("Severidad"), "INFO");
    expect(await screen.findByText("Sin alertas para los filtros aplicados")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
    expect(await screen.findByText("Sitio principal: fuera de servicio")).toBeInTheDocument();
  });

  it("sin alertas muestra un estado vacío claro", async () => {
    setup({ list: () => page([]) });
    expect(await screen.findByText("No hay alertas")).toBeInTheDocument();
  });

  it("muestra el rechazo del backend al marcar y los errores de carga", async () => {
    setup({ extra: { "PATCH /alerts/1": () => json({ detail: "No tienes permisos para esta acción" }, 403) } });
    await userEvent.click(await screen.findByRole("button", { name: "Marcar como leída: Sitio principal: fuera de servicio" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No tienes permisos para esta acción");
  });

  it("error de carga con reintento", async () => {
    let n = 0;
    setup({ extra: { "GET /alerts": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page([critical]))) } });
    expect(await screen.findByText(/No se pudieron cargar las alertas: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Sitio principal: fuera de servicio")).toBeInTheDocument();
  });

  it("pagina", async () => {
    const twenty = Array.from({ length: 20 }, (_, i) => mkAlert({ id: 100 + i, title: `Alerta ${i}` }));
    const { calls } = setup({ list: (p) => (p.get("page") === "2" ? page([mkAlert({ id: 300, title: "Última alerta" })], 21, 2, 2) : page(twenty, 21, 1, 2)) });
    expect(await screen.findByText("Mostrando 1–20 de 21")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByText("Última alerta")).toBeInTheDocument();
    expect(calls.at(-1)!.get("page")).toBe("2");
  });
});
