import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkHistory, mkMonitor, mockApi, renderApp, viewer } from "../../test/helpers";
import type { HistoryEntry } from "../../services/incidents";
import type { Page } from "../../services/monitors";

const page = (items: HistoryEntry[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 20) : 0): Page<HistoryEntry> => ({ items, total, page: pageNo, page_size: 20, pages });
const rows = [
  mkHistory(),
  mkHistory({ id: 2, monitor_id: 2, monitor_name: "Base de datos", status: "OFFLINE", http_status: null, response_time_ms: null, error_message: "No se pudo conectar al puerto 5432: Connection refused" }),
];

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(opts: { list?: (p: URLSearchParams) => Page<HistoryEntry>; extra?: Record<string, Handler>; path?: string } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  mockApi({
    "GET /auth/me": () => json(viewer),
    "GET /history": (_, p) => { calls.push(p!); return json(opts.list ? opts.list(p!) : page(rows)); },
    "GET /monitors": () => json({ items: [mkMonitor(), mkMonitor({ id: 2, name: "Base de datos" })], total: 2, page: 1, page_size: 100, pages: 1 }),
    ...opts.extra,
  });
  renderApp(opts.path ?? "/history");
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Historial", () => {
  it("lista las comprobaciones de todos los monitores con su resultado", async () => {
    setup();
    expect(await screen.findByRole("link", { name: "Base de datos" })).toHaveAttribute("href", "/monitors/2");
    const body = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(within(body[0]).getByText("ONLINE")).toBeInTheDocument();
    expect(within(body[0]).getByText("123 ms")).toBeInTheDocument();
    expect(within(body[1]).getByText("OFFLINE")).toBeInTheDocument();
    expect(within(body[1]).getByText(/Connection refused/)).toBeInTheDocument();
  });

  it("por defecto muestra las últimas 24 horas y permite ampliar el período", async () => {
    const { calls } = setup();
    await screen.findByRole("link", { name: "Base de datos" });
    expect(Math.abs(Date.parse(calls[0].get("since")!) - (Date.now() - 86_400_000))).toBeLessThan(10_000);
    await userEvent.selectOptions(screen.getByLabelText("Período"), "all");
    await vi.waitFor(() => expect(calls.at(-1)!.get("since")).toBeNull());
  });

  it("filtra por monitor y resultado, y toma el monitor de la URL", async () => {
    const { calls } = setup({ path: "/history?monitor_id=2" });
    await screen.findByRole("link", { name: "Base de datos" });
    expect(calls[0].get("monitor_id")).toBe("2");
    await userEvent.selectOptions(screen.getByLabelText("Resultado"), "OFFLINE");
    await vi.waitFor(() => expect(calls.at(-1)!.get("status")).toBe("OFFLINE"));
    expect(calls.at(-1)!.get("page")).toBe("1");
  });

  it("estados vacíos", async () => {
    const { calls } = setup({ list: (p) => (p.get("status") ? page([]) : page([])) });
    expect(await screen.findByText("Sin comprobaciones para los filtros aplicados")).toBeInTheDocument(); // 24 h por defecto
    await userEvent.selectOptions(screen.getByLabelText("Período"), "all");
    expect(await screen.findByText("Aún no hay comprobaciones")).toBeInTheDocument();
    expect(calls.length).toBeGreaterThan(1);
  });

  it("error de carga con reintento", async () => {
    let n = 0;
    setup({ extra: { "GET /history": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page(rows))) } });
    expect(await screen.findByText(/No se pudo cargar el historial: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("link", { name: "Base de datos" })).toBeInTheDocument();
  });

  it("pagina", async () => {
    const twenty = Array.from({ length: 20 }, (_, i) => mkHistory({ id: 100 + i, monitor_name: `Mon ${i}` }));
    const { calls } = setup({ list: (p) => (p.get("page") === "2" ? page([mkHistory({ id: 300, monitor_name: "Último" })], 21, 2, 2) : page(twenty, 21, 1, 2)) });
    expect(await screen.findByText("Mostrando 1–20 de 21")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByRole("link", { name: "Último" })).toBeInTheDocument();
    expect(calls.at(-1)!.get("page")).toBe("2");
  });
});
