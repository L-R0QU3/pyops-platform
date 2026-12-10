import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkAsset, mkMonitor, mkResult, mockApi, renderApp, viewer } from "../../test/helpers";
import type { Monitor } from "../../services/monitors";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const stats = { window_hours: 24, checks: 12, availability_percent: 91.67, avg_response_ms: 140.5 };
const results = [
  mkResult({ id: 3, status: "OFFLINE", http_status: 500, response_time_ms: 90, error_message: "El servidor respondió HTTP 500" }),
  mkResult({ id: 2, status: "ONLINE" }),
  mkResult({ id: 1, status: "WARNING", http_status: 404, error_message: "El servidor respondió HTTP 404" }),
];
const pageOf = (items = results, total = items.length, page = 1, pages = 1) => ({ items, total, page, page_size: 20, pages });

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(user: User = tech, monitor: Monitor = mkMonitor(), extra: Record<string, Handler> = {}, path = "/monitors/1") {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  const spy = mockApi({
    "GET /auth/me": () => json(user),
    "GET /monitors/1": () => json(monitor),
    "GET /monitors/1/stats": () => json(stats),
    "GET /monitors/1/history": (_, p) => { calls.push(p!); return json(pageOf()); },
    "GET /assets": () => json({ items: [mkAsset()], total: 1, page: 1, page_size: 100, pages: 1 }),
    ...extra,
  });
  renderApp(path);
  return { spy, calls };
}
const called = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) =>
  spy.mock.calls.some(([u, i]) => String(u).endsWith(suffix) && (i?.method ?? "GET") === method);

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Monitoreo — detalle", () => {
  it("muestra datos, estadísticas, gráfico e historial", async () => {
    setup(tech, mkMonitor({ warning_threshold_ms: 2000, asset_id: 7, asset_name: "Servidor Web" }));
    expect(await screen.findByRole("heading", { name: "Sitio principal" })).toBeInTheDocument();
    expect(screen.getByText("https://example.com/salud")).toBeInTheDocument();
    expect(screen.getByText("2000 ms")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Servidor Web" })).toHaveAttribute("href", "/assets/7");
    expect(await screen.findByTestId("stat-checks")).toHaveTextContent("12");
    expect(screen.getByTestId("stat-availability")).toHaveTextContent("91,67 %");
    expect(screen.getByTestId("stat-avg")).toHaveTextContent("141 ms");
    expect(await screen.findByLabelText("Gráfico de tiempo de respuesta")).toBeInTheDocument();
    const table = within(await screen.findByRole("table"));
    expect(table.getByText("El servidor respondió HTTP 500")).toBeInTheDocument();
    expect(table.getAllByText("ONLINE").length).toBeGreaterThan(0);
    expect(table.getByText("500")).toBeInTheDocument();
  });

  it("estados vacíos sin comprobaciones (no inventa datos)", async () => {
    setup(tech, mkMonitor({ current_status: "UNKNOWN", last_checked_at: null }), {
      "GET /monitors/1/stats": () => json({ window_hours: 24, checks: 0, availability_percent: null, avg_response_ms: null }),
      "GET /monitors/1/history": () => json(pageOf([], 0, 1, 0)),
    });
    expect(await screen.findByText("Aún no hay comprobaciones")).toBeInTheDocument();
    expect(screen.getByText("Aún no hay tiempos de respuesta registrados")).toBeInTheDocument();
    expect(await screen.findByTestId("stat-availability")).toHaveTextContent("—");
    expect(screen.getByTestId("stat-avg")).toHaveTextContent("—");
  });

  it("filtra el historial por resultado y pagina", async () => {
    const { calls } = setup(tech, mkMonitor(), { "GET /monitors/1/history": (_, p) => { calls.push(p!); return json(pageOf(results, 45, Number(p!.get("page")), 3)); } });
    await screen.findByRole("table");
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    await vi.waitFor(() => expect(calls.some((p) => p.get("page") === "2" && p.get("page_size") === "20")).toBe(true));
    await userEvent.selectOptions(screen.getByLabelText("Resultado"), "OFFLINE");
    await vi.waitFor(() => expect(calls.at(-1)!.get("status")).toBe("OFFLINE"));
    expect(calls.at(-1)!.get("page")).toBe("1");  // al filtrar vuelve a la página 1
  });

  it("un usuario de consulta no ve acciones", async () => {
    setup(viewer);
    await screen.findByRole("heading", { name: "Sitio principal" });
    for (const name of ["Comprobar ahora", "Pausar", "Editar", "Archivar"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("comprueba ahora y muestra el resultado", async () => {
    const { spy } = setup(tech, mkMonitor(), {
      "POST /monitors/1/check": () => json({ monitor: mkMonitor(), result: mkResult({ status: "OFFLINE", response_time_ms: null, error_message: "Tiempo de espera agotado (10 s)" }) }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Comprobar ahora" }));
    expect(await screen.findByText("Resultado: OFFLINE — Tiempo de espera agotado (10 s)")).toBeInTheDocument();
    expect(called(spy, "POST", "/monitors/1/check")).toBe(true);
  });

  it("pausa y archiva con confirmación", async () => {
    const { spy } = setup(tech, mkMonitor(), {
      "PATCH /monitors/1": () => json(mkMonitor({ is_enabled: false })),
      "DELETE /monitors/1": () => json(mkMonitor({ is_archived: true, is_enabled: false })),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Pausar" }));
    await vi.waitFor(() => expect(called(spy, "PATCH", "/monitors/1")).toBe(true));
    await userEvent.click(screen.getByRole("button", { name: "Archivar" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archivar" }));
    await vi.waitFor(() => expect(called(spy, "DELETE", "/monitors/1")).toBe(true));
  });

  it("monitor archivado: aviso y solo Restaurar", async () => {
    setup(tech, mkMonitor({ is_archived: true, is_enabled: false }));
    expect(await screen.findByText("Archivado")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restaurar" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Comprobar ahora" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Editar" })).not.toBeInTheDocument();
  });

  it("muestra un monitor pausado", async () => {
    setup(tech, mkMonitor({ is_enabled: false }));
    expect(await screen.findByText("Pausado")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reanudar" })).toBeInTheDocument();
  });

  it("muestra el error cuando el monitor no existe", async () => {
    setup(tech, mkMonitor(), { "GET /monitors/1": () => json({ detail: "Monitor no encontrado" }, 404) });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Monitor no disponible");
    expect(alert).toHaveTextContent("Monitor no encontrado");
  });

  it("rechaza un identificador inválido sin llamar a la API de monitores", async () => {
    const { spy } = setup(tech, mkMonitor(), {}, "/monitors/abc");
    expect(await screen.findByText("Identificador de monitor inválido")).toBeInTheDocument();
    expect(spy.mock.calls.some(([u]) => String(u).includes("/monitors/"))).toBe(false);
  });
});
