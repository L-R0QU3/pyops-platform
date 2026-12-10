import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkEvent, mkMonitor, mockApi, renderApp, viewer } from "../../test/helpers";
import type { IncidentEvent } from "../../services/incidents";
import type { Page } from "../../services/monitors";

const page = (items: IncidentEvent[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 20) : 0): Page<IncidentEvent> => ({ items, total, page: pageNo, page_size: 20, pages });
const down = mkEvent();
const up = mkEvent({ id: 2, event_type: "WENT_ONLINE", previous_status: "OFFLINE", new_status: "ONLINE", message: "Sitio principal volvió a estar disponible (antes: OFFLINE)" });
const gone = mkEvent({ id: 3, monitor_id: null, monitor_name: null, event_type: "EXECUTION_ERROR", previous_status: "ONLINE", new_status: "UNKNOWN", message: "No se pudo comprobar Antiguo" });

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(opts: { list?: (p: URLSearchParams) => Page<IncidentEvent>; extra?: Record<string, Handler>; path?: string } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  mockApi({
    "GET /auth/me": () => json(viewer),
    "GET /events": (_, p) => { calls.push(p!); return json(opts.list ? opts.list(p!) : page([up, down, gone])); },
    "GET /monitors": () => json({ items: [mkMonitor(), mkMonitor({ id: 2, name: "Base de datos" })], total: 2, page: 1, page_size: 100, pages: 1 }),
    ...opts.extra,
  });
  renderApp(opts.path ?? "/events");
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Eventos", () => {
  it("lista eventos con tipo legible y el cambio de estado", async () => {
    setup();
    await screen.findByRole("table");
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(within(rows[0]).getByText("OFFLINE")).toBeInTheDocument();
    expect(within(rows[0]).getByText("ONLINE")).toBeInTheDocument();
    expect(within(rows[0]).getByRole("link", { name: "Sitio principal" })).toHaveAttribute("href", "/monitors/1");
    expect(within(rows[1]).getByText("Servicio caído")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Error de ejecución")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Monitor eliminado")).toBeInTheDocument(); // monitor_id null
    expect(screen.getByText(/solo cuando el estado de un servicio cambia/)).toBeInTheDocument();
  });

  it("los filtros se envían a la API, incluido el período relativo a ahora", async () => {
    const { calls } = setup();
    await screen.findByRole("table");
    expect(calls[0].get("since")).toBeNull(); // por defecto: todo el historial
    await userEvent.selectOptions(screen.getByLabelText("Tipo de evento"), "WENT_OFFLINE");
    await vi.waitFor(() => expect(calls.at(-1)!.get("event_type")).toBe("WENT_OFFLINE"));
    await userEvent.selectOptions(await screen.findByLabelText("Monitor"), "2");
    await vi.waitFor(() => expect(calls.at(-1)!.get("monitor_id")).toBe("2"));
    await userEvent.selectOptions(screen.getByLabelText("Período"), "7d");
    await vi.waitFor(() => expect(calls.at(-1)!.get("since")).not.toBeNull());
    const since = Date.parse(calls.at(-1)!.get("since")!);
    expect(Math.abs(since - (Date.now() - 7 * 86_400_000))).toBeLessThan(10_000);
  });

  it("toma el monitor de la URL (enlace desde el detalle del monitor)", async () => {
    const { calls } = setup({ path: "/events?monitor_id=2" });
    await screen.findByRole("table");
    expect(calls[0].get("monitor_id")).toBe("2");
  });

  it("estados vacíos: sin eventos y sin resultados con filtros", async () => {
    const { calls } = setup({ list: (p) => (p.get("event_type") ? page([]) : page([down])) });
    await screen.findByRole("table");
    await userEvent.selectOptions(screen.getByLabelText("Tipo de evento"), "WENT_ONLINE");
    expect(await screen.findByText("Sin eventos para los filtros aplicados")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
    expect(within(await screen.findByRole("table")).getByText("Servicio caído")).toBeInTheDocument();
    expect(calls.at(-1)!.get("event_type")).toBeNull();
  });

  it("sin eventos explica cuándo aparecerán", async () => {
    setup({ list: () => page([]) });
    expect(await screen.findByText("Aún no hay eventos")).toBeInTheDocument();
    expect(screen.getByText(/cuando un servicio cambie de estado/)).toBeInTheDocument();
  });

  it("error de carga con reintento", async () => {
    let n = 0;
    setup({ extra: { "GET /events": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page([down]))) } });
    expect(await screen.findByText(/No se pudieron cargar los eventos: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(within(await screen.findByRole("table")).getByText("Servicio caído")).toBeInTheDocument();
  });

  it("pagina", async () => {
    const twenty = Array.from({ length: 20 }, (_, i) => mkEvent({ id: 100 + i, message: `Evento ${i}` }));
    const { calls } = setup({ list: (p) => (p.get("page") === "2" ? page([mkEvent({ id: 300, message: "Evento final" })], 21, 2, 2) : page(twenty, 21, 1, 2)) });
    expect(await screen.findByText("Mostrando 1–20 de 21")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByText("Evento final")).toBeInTheDocument();
    expect(calls.at(-1)!.get("page")).toBe("2");
  });
});
