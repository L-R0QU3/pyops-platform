import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkAsset, mkMonitor, mkResult, mockApi, renderApp, viewer } from "../../test/helpers";
import type { Monitor, Page } from "../../services/monitors";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const page = (items: Monitor[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 20) : 0): Page<Monitor> => ({
  items, total, page: pageNo, page_size: 20, pages,
});
const m1 = mkMonitor();
const m2 = mkMonitor({ id: 2, name: "Base de datos", check_type: "tcp", target: "db.example.com", port: 5432, current_status: "OFFLINE", is_enabled: false });

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(opts: { user?: User; list?: (p: URLSearchParams) => Page<Monitor>; extra?: Record<string, Handler> } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  const spy = mockApi({
    "GET /auth/me": () => json(opts.user ?? tech),
    "GET /monitors": (_, p) => {
      calls.push(p!);
      return json(opts.list ? opts.list(p!) : page([m1, m2]));
    },
    "GET /assets": () => json({ items: [mkAsset({ id: 7, name: "Servidor Web", inventory_code: "SRV-1" })], total: 1, page: 1, page_size: 100, pages: 1 }),
    ...opts.extra,
  });
  renderApp("/monitors");
  return { calls, spy };
}
const bodyOf = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) => {
  const c = spy.mock.calls.find(([u, i]) => String(u).endsWith(suffix) && i?.method === method);
  return c ? JSON.parse(String(c[1]?.body ?? "null")) : undefined;
};
const called = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) =>
  spy.mock.calls.some(([u, i]) => String(u).endsWith(suffix) && (i?.method ?? "GET") === method);

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Monitoreo — listado", () => {
  it("lista monitores con estado, pausa y acciones para un técnico", async () => {
    setup();
    expect(await screen.findByRole("link", { name: "Sitio principal" })).toHaveAttribute("href", "/monitors/1");
    const table = within(screen.getByRole("table"));
    expect(table.getByText("ONLINE")).toBeInTheDocument();
    expect(table.getByText("OFFLINE")).toBeInTheDocument();
    expect(table.getByText("Pausado")).toBeInTheDocument();
    expect(table.getByText("db.example.com:5432")).toBeInTheDocument();
    expect(screen.getByText("Mostrando 1–2 de 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Nuevo monitor/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Comprobar ahora Sitio principal" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pausar Sitio principal" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reanudar Base de datos" })).toBeInTheDocument();
  });

  it("un usuario de consulta solo puede ver", async () => {
    setup({ user: viewer });
    await screen.findByRole("link", { name: "Sitio principal" });
    for (const name of [/Nuevo monitor/, /Comprobar/, /Pausar/, /Editar/, /Archivar/]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("estados vacíos", async () => {
    setup({ list: () => page([]) });
    expect(await screen.findByText("Aún no hay monitores registrados")).toBeInTheDocument();
  });

  it("sin resultados con filtros permite limpiarlos", async () => {
    const { calls } = setup({ list: (p) => (p.get("q") ? page([]) : page([m1])) });
    await screen.findByRole("link", { name: "Sitio principal" });
    await userEvent.type(screen.getByLabelText("Buscar"), "zzz");
    expect(await screen.findByText("Sin resultados para los filtros aplicados")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
    expect(await screen.findByRole("link", { name: "Sitio principal" })).toBeInTheDocument();
    expect(calls.at(-1)!.get("q")).toBeNull();
  });

  it("los filtros se envían a la API (con debounce en la búsqueda)", async () => {
    const { calls } = setup();
    await screen.findByRole("link", { name: "Sitio principal" });
    await userEvent.type(screen.getByLabelText("Buscar"), "db");
    await vi.waitFor(() => expect(calls.some((p) => p.get("q") === "db")).toBe(true));
    expect(calls.some((p) => p.get("q") === "d")).toBe(false);
    await userEvent.selectOptions(screen.getByLabelText("Tipo"), "tcp");
    await vi.waitFor(() => expect(calls.at(-1)!.get("check_type")).toBe("tcp"));
    await userEvent.selectOptions(screen.getByLabelText("Estado"), "OFFLINE");
    await vi.waitFor(() => expect(calls.at(-1)!.get("status")).toBe("OFFLINE"));
    await userEvent.selectOptions(screen.getByLabelText("Ejecución"), "false");
    await vi.waitFor(() => expect(calls.at(-1)!.get("enabled")).toBe("false"));
    await userEvent.click(screen.getByLabelText("Ver archivados"));
    await vi.waitFor(() => expect(calls.at(-1)!.get("archived")).toBe("true"));
  });

  it("pagina", async () => {
    const twenty = Array.from({ length: 20 }, (_, i) => mkMonitor({ id: 100 + i, name: `Mon ${i}` }));
    const { calls } = setup({ list: (p) => (p.get("page") === "2" ? page([mkMonitor({ id: 300, name: "Último" })], 21, 2, 2) : page(twenty, 21, 1, 2)) });
    expect(await screen.findByText("Mostrando 1–20 de 21")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByRole("link", { name: "Último" })).toBeInTheDocument();
    expect(calls.at(-1)!.get("page")).toBe("2");
  });

  it("error y reintento", async () => {
    let n = 0;
    setup({ extra: { "GET /monitors": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page([m1]))) } });
    expect(await screen.findByText(/No se pudieron cargar los monitores: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("link", { name: "Sitio principal" })).toBeInTheDocument();
  });
});

describe("Monitoreo — crear y editar", () => {
  async function openForm() {
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo monitor/ }));
    return within(screen.getByRole("dialog"));
  }

  it("valida el formulario sin llamar a la API", async () => {
    const { spy } = setup();
    const d = await openForm();
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(d.getByText("Ingresa un nombre")).toBeInTheDocument();
    expect(d.getByText("Ingresa la URL")).toBeInTheDocument();
    expect(called(spy, "POST", "/monitors")).toBe(false);
  });

  it("valida puerto TCP, intervalos y umbral", async () => {
    const { spy } = setup();
    const d = await openForm();
    await userEvent.selectOptions(d.getByLabelText("Tipo de comprobación"), "tcp");
    expect(d.getByLabelText("Host o IP")).toBeInTheDocument();
    await userEvent.type(d.getByLabelText("Nombre"), "DB");
    await userEvent.type(d.getByLabelText("Host o IP"), "db.example.com");
    await userEvent.clear(d.getByLabelText("Intervalo (s)"));
    await userEvent.type(d.getByLabelText("Intervalo (s)"), "20");
    await userEvent.clear(d.getByLabelText("Tiempo de espera (s)"));
    await userEvent.type(d.getByLabelText("Tiempo de espera (s)"), "30");
    await userEvent.type(d.getByLabelText("Advertir si tarda más de (ms)"), "99999");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(d.getByText("Indica un puerto entre 1 y 65535")).toBeInTheDocument();
    expect(d.getByText("El intervalo debe estar entre 30 y 86400 segundos")).toBeInTheDocument();
    expect(d.getByText("El tiempo de espera no puede ser mayor que el intervalo")).toBeInTheDocument();
    expect(d.getByText("Debe ser mayor que 0 y menor que el tiempo de espera")).toBeInTheDocument();
    expect(called(spy, "POST", "/monitors")).toBe(false);
  });

  it("crea un monitor HTTPS con activo asociado y refresca el listado", async () => {
    const created = mkMonitor({ id: 9, name: "API pública", target: "https://api.example.org/" });
    const items = [m1];
    const { spy } = setup({ list: () => page(items), extra: { "POST /monitors": () => { items.push(created); return json(created, 201); } } });
    const d = await openForm();
    await userEvent.type(d.getByLabelText("Nombre"), "API pública");
    await userEvent.type(d.getByLabelText("URL"), "https://api.example.org/");
    await userEvent.selectOptions(await d.findByLabelText("Activo asociado"), "7");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("link", { name: "API pública" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(bodyOf(spy, "POST", "/monitors")).toEqual({
      name: "API pública", check_type: "https", target: "https://api.example.org/", port: null, interval_seconds: 60,
      timeout_seconds: 10, warning_threshold_ms: null, is_enabled: true, asset_id: 7,
    });
  });

  it("crea un monitor TCP enviando el puerto", async () => {
    const { spy } = setup({ extra: { "POST /monitors": () => json(mkMonitor({ id: 10 }), 201) } });
    const d = await openForm();
    await userEvent.selectOptions(d.getByLabelText("Tipo de comprobación"), "tcp");
    await userEvent.type(d.getByLabelText("Nombre"), "Postgres");
    await userEvent.type(d.getByLabelText("Host o IP"), "db.example.com");
    await userEvent.type(d.getByLabelText("Puerto"), "5432");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    await vi.waitFor(() => expect(bodyOf(spy, "POST", "/monitors")).toMatchObject({ check_type: "tcp", target: "db.example.com", port: 5432 }));
  });

  it("muestra el rechazo de seguridad del backend (SSRF) y mantiene el formulario", async () => {
    setup({ extra: { "POST /monitors": () => json({ detail: "La dirección IP no está permitida (privada, loopback, link-local, metadatos u otra red interna)" }, 422) } });
    const d = await openForm();
    expect(d.getByText(/Direcciones privadas, loopback, link-local y de metadatos cloud están bloqueadas/)).toBeInTheDocument();
    await userEvent.type(d.getByLabelText("Nombre"), "Interno");
    await userEvent.type(d.getByLabelText("URL"), "https://127.0.0.1/");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La dirección IP no está permitida");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("edita un monitor con los datos precargados", async () => {
    const { spy } = setup({ extra: { "PATCH /monitors/1": () => json({ ...m1, name: "Renombrado" }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Editar Sitio principal" }));
    const d = within(screen.getByRole("dialog"));
    expect(d.getByLabelText("Nombre")).toHaveValue("Sitio principal");
    expect(d.getByLabelText("URL")).toHaveValue("https://example.com/salud");
    expect(d.queryByLabelText(/Empezar a comprobar/)).not.toBeInTheDocument();
    fireEvent.change(d.getByLabelText("Nombre"), { target: { value: "Renombrado" } });
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    await vi.waitFor(() => expect(bodyOf(spy, "PATCH", "/monitors/1")).toMatchObject({ name: "Renombrado", target: "https://example.com/salud", port: null }));
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

describe("Monitoreo — acciones", () => {
  it("comprueba ahora y muestra el resultado", async () => {
    const result = mkResult({ response_time_ms: 87.6 });
    const { spy } = setup({ extra: { "POST /monitors/1/check": () => json({ monitor: m1, result }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Comprobar ahora Sitio principal" }));
    expect(await screen.findByText("Sitio principal: ONLINE (88 ms)")).toBeInTheDocument();
    expect(called(spy, "POST", "/monitors/1/check")).toBe(true);
  });

  it("muestra el error cuando la comprobación se rechaza (límite de frecuencia)", async () => {
    setup({ extra: { "POST /monitors/1/check": () => json({ detail: "Este monitor se comprobó hace menos de 10 s. Espera un momento" }, 429) } });
    await userEvent.click(await screen.findByRole("button", { name: "Comprobar ahora Sitio principal" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("menos de 10 s");
  });

  it("pausa, reanuda y muestra el conflicto del activo archivado", async () => {
    const { spy } = setup({
      extra: {
        "PATCH /monitors/1": () => json({ ...m1, is_enabled: false }),
        "PATCH /monitors/2": () => json({ detail: "El activo asociado está archivado: restáuralo antes de reactivar el monitor" }, 409),
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Pausar Sitio principal" }));
    await vi.waitFor(() => expect(bodyOf(spy, "PATCH", "/monitors/1")).toEqual({ is_enabled: false }));
    await userEvent.click(screen.getByRole("button", { name: "Reanudar Base de datos" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("restáuralo antes de reactivar");
  });

  it("pide confirmación antes de archivar", async () => {
    const { spy } = setup({ extra: { "DELETE /monitors/1": () => json({ ...m1, is_archived: true }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Archivar Sitio principal" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("quedará pausado hasta que lo reanudes");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(called(spy, "DELETE", "/monitors/1")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Archivar Sitio principal" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archivar" }));
    await vi.waitFor(() => expect(called(spy, "DELETE", "/monitors/1")).toBe(true));
  });

  it("restaura un monitor archivado", async () => {
    const archived = mkMonitor({ is_archived: true, is_enabled: false });
    const { spy } = setup({
      list: (p) => (p.get("archived") === "true" ? page([archived]) : page([m1])),
      extra: { "POST /monitors/1/restore": () => json({ ...archived, is_archived: false }) },
    });
    await screen.findByRole("link", { name: "Sitio principal" });
    await userEvent.click(screen.getByLabelText("Ver archivados"));
    await userEvent.click(await screen.findByRole("button", { name: "Restaurar Sitio principal" }));
    await vi.waitFor(() => expect(called(spy, "POST", "/monitors/1/restore")).toBe(true));
    expect(screen.queryByRole("button", { name: /Editar/ })).not.toBeInTheDocument();
  });
});
