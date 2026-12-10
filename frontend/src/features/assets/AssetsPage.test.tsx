import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkAsset, mockApi, renderApp, viewer } from "../../test/helpers";
import type { Asset, AssetPage } from "../../services/assets";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };

const page = (items: Asset[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 20) : 0): AssetPage => ({
  items, total, page: pageNo, page_size: 20, pages,
});
const a1 = mkAsset();
const a2 = mkAsset({ id: 2, name: "Servidor Archivos", inventory_code: "SRV-001", asset_type: "Servidor", status: "in_repair", location: null, responsible: null });

function setup(opts: { user?: User; list?: (p: URLSearchParams) => AssetPage; extra?: Record<string, (init?: RequestInit, p?: URLSearchParams) => Response> } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  const spy = mockApi({
    "GET /auth/me": () => json(opts.user ?? tech),
    "GET /assets": (_, p) => {
      calls.push(p!);
      return json(opts.list ? opts.list(p!) : page([a1, a2]));
    },
    "GET /assets/types": () => json(["Laptop", "Servidor"]),
    ...opts.extra,
  });
  renderApp("/assets");
  return { calls, spy };
}
const sent = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) => {
  const c = spy.mock.calls.find(([url, init]) => String(url).endsWith(suffix) && init?.method === method);
  return c ? JSON.parse(String(c[1]?.body ?? "null")) : undefined;
};
const hasCall = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) =>
  spy.mock.calls.some(([url, init]) => String(url).endsWith(suffix) && (init?.method ?? "GET") === method);

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Activos — listado", () => {
  it("lista los activos y muestra acciones de escritura a un técnico", async () => {
    setup();
    expect(await screen.findByRole("link", { name: "Laptop Ventas" })).toHaveAttribute("href", "/assets/1");
    expect(screen.getByText("Mostrando 1–2 de 2")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("En reparación")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Nuevo activo/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar Laptop Ventas" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Archivar Laptop Ventas" })).toBeInTheDocument();
  });

  it("un usuario de consulta solo puede ver", async () => {
    setup({ user: viewer });
    await screen.findByRole("link", { name: "Laptop Ventas" });
    expect(screen.queryByRole("button", { name: /Nuevo activo/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Editar/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Archivar/ })).not.toBeInTheDocument();
  });

  it("estado vacío sin activos (con sugerencia según el rol)", async () => {
    setup({ list: () => page([]) });
    expect(await screen.findByText("Aún no hay activos registrados")).toBeInTheDocument();
    expect(screen.getByText(/Crea el primero/)).toBeInTheDocument();
  });

  it("estado vacío para consulta no sugiere crear", async () => {
    setup({ user: viewer, list: () => page([]) });
    expect(await screen.findByText(/Un técnico o administrador puede registrarlos/)).toBeInTheDocument();
  });

  it("sin resultados con filtros permite limpiarlos", async () => {
    const { calls } = setup({ list: (p) => (p.get("q") ? page([]) : page([a1])) });
    await screen.findByRole("link", { name: "Laptop Ventas" });
    await userEvent.type(screen.getByLabelText("Buscar"), "zzz");
    // El buscador espera a que termines de escribir (debounce): con la suite en paralelo, 1 s de margen se queda corto.
    expect(await screen.findByText("Sin resultados para los filtros aplicados", {}, { timeout: 3000 })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
    expect(await screen.findByRole("link", { name: "Laptop Ventas" })).toBeInTheDocument();
    expect(calls.at(-1)!.get("q")).toBeNull();
  });

  it("la búsqueda espera a que termines de escribir (debounce) y vuelve a la página 1", async () => {
    const { calls } = setup();
    await screen.findByRole("link", { name: "Laptop Ventas" });
    await userEvent.type(screen.getByLabelText("Buscar"), "srv");
    await vi.waitFor(() => expect(calls.some((p) => p.get("q") === "srv")).toBe(true));
    expect(calls.some((p) => ["s", "sr"].includes(p.get("q") ?? ""))).toBe(false);
    expect(calls.at(-1)!.get("page")).toBe("1");
  });

  it("los filtros de tipo, estado y archivados se envían a la API", async () => {
    const { calls } = setup();
    await screen.findByRole("link", { name: "Laptop Ventas" });
    await userEvent.selectOptions(screen.getByLabelText("Tipo"), "Servidor");
    await vi.waitFor(() => expect(calls.at(-1)!.get("asset_type")).toBe("Servidor"));
    await userEvent.selectOptions(screen.getByLabelText("Estado"), "in_repair");
    await vi.waitFor(() => expect(calls.at(-1)!.get("status")).toBe("in_repair"));
    await userEvent.click(screen.getByLabelText("Ver archivados"));
    await vi.waitFor(() => expect(calls.at(-1)!.get("archived")).toBe("true"));
  });

  it("pagina con Anterior/Siguiente", async () => {
    const twenty = Array.from({ length: 20 }, (_, i) => mkAsset({ id: 100 + i, name: `Equipo ${i}`, inventory_code: `E-${i}` }));
    const { calls } = setup({
      list: (p) => (p.get("page") === "2" ? page([mkAsset({ id: 200, name: "Último equipo", inventory_code: "E-LAST" })], 21, 2, 2) : page(twenty, 21, 1, 2)),
    });
    expect(await screen.findByText("Mostrando 1–20 de 21")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByRole("link", { name: "Último equipo" })).toBeInTheDocument();
    expect(calls.at(-1)!.get("page")).toBe("2");
    expect(screen.getByText("Mostrando 21–21 de 21")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Siguiente" })).toBeDisabled();
  });

  it("ordena al hacer clic en los encabezados", async () => {
    const { calls } = setup();
    await screen.findByRole("link", { name: "Laptop Ventas" });
    await userEvent.click(screen.getByRole("button", { name: /^Nombre/ }));
    await vi.waitFor(() => expect(calls.at(-1)!.get("order")).toBe("desc"));
    await userEvent.click(screen.getByRole("button", { name: /^Código/ }));
    await vi.waitFor(() => expect(calls.at(-1)!.get("sort")).toBe("inventory_code"));
    expect(calls.at(-1)!.get("order")).toBe("asc");
  });

  it("muestra el error de la API y permite reintentar", async () => {
    let n = 0;
    setup({ list: () => { throw new Error("no usado"); }, extra: { "GET /assets": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page([a1]))) } });
    expect(await screen.findByText(/No se pudieron cargar los activos: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("link", { name: "Laptop Ventas" })).toBeInTheDocument();
  });
});

describe("Activos — crear, editar, archivar", () => {
  it("valida el formulario sin llamar a la API", async () => {
    const { spy } = setup();
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo activo/ }));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(screen.getByText("Ingresa el nombre del equipo")).toBeInTheDocument();
    expect(screen.getByText("Ingresa el código de inventario")).toBeInTheDocument();
    expect(screen.getByText("Indica el tipo de equipo")).toBeInTheDocument();
    expect(hasCall(spy, "POST", "/assets")).toBe(false);
  });

  it("valida que la garantía no sea anterior a la adquisición", async () => {
    const { spy } = setup();
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo activo/ }));
    const d = within(screen.getByRole("dialog"));
    await userEvent.type(d.getByLabelText("Nombre"), "Equipo X");
    await userEvent.type(d.getByLabelText("Código de inventario"), "X-1");
    await userEvent.type(d.getByLabelText("Tipo de equipo"), "Laptop");
    fireEvent.change(d.getByLabelText("Fecha de adquisición"), { target: { value: "2025-06-01" } });
    fireEvent.change(d.getByLabelText("Garantía hasta"), { target: { value: "2025-01-01" } });
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(screen.getByText("La garantía no puede terminar antes de la adquisición")).toBeInTheDocument();
    expect(hasCall(spy, "POST", "/assets")).toBe(false);
  });

  it("crea un activo enviando vacíos como null y refresca el listado", async () => {
    const created = mkAsset({ id: 9, name: "Router Piso 1", inventory_code: "NET-1", asset_type: "Router" });
    const items = [a1];
    const { spy } = setup({
      list: () => page(items),
      extra: { "POST /assets": () => { items.push(created); return json(created, 201); } },
    });
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo activo/ }));
    const d = within(screen.getByRole("dialog"));
    await userEvent.type(d.getByLabelText("Nombre"), "Router Piso 1");
    await userEvent.type(d.getByLabelText("Código de inventario"), "NET-1");
    await userEvent.type(d.getByLabelText("Tipo de equipo"), "Router");
    await userEvent.type(d.getByLabelText("Dirección IP"), "10.0.0.1");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("link", { name: "Router Piso 1" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sent(spy, "POST", "/assets")).toMatchObject({
      name: "Router Piso 1", inventory_code: "NET-1", asset_type: "Router", ip_address: "10.0.0.1",
      status: "active", manufacturer: null, acquisition_date: null, notes: null,
    });
  });

  it("muestra el error del backend (código duplicado) y mantiene el formulario", async () => {
    setup({ extra: { "POST /assets": () => json({ detail: "Ya existe un activo con ese código de inventario" }, 409) } });
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo activo/ }));
    const d = within(screen.getByRole("dialog"));
    await userEvent.type(d.getByLabelText("Nombre"), "Duplicado");
    await userEvent.type(d.getByLabelText("Código de inventario"), "INV-001");
    await userEvent.type(d.getByLabelText("Tipo de equipo"), "Laptop");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ya existe un activo con ese código de inventario");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("edita un activo con los datos precargados", async () => {
    const { spy } = setup({ extra: { "PATCH /assets/1": () => json({ ...a1, location: "Bodega" }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Editar Laptop Ventas" }));
    const d = within(screen.getByRole("dialog"));
    expect(d.getByLabelText("Nombre")).toHaveValue("Laptop Ventas");
    expect(d.getByLabelText("Ubicación")).toHaveValue("Oficina 1");
    await userEvent.clear(d.getByLabelText("Ubicación"));
    await userEvent.type(d.getByLabelText("Ubicación"), "Bodega");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    await vi.waitFor(() => expect(sent(spy, "PATCH", "/assets/1")).toMatchObject({ location: "Bodega", name: "Laptop Ventas" }));
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("pide confirmación antes de archivar y permite cancelar", async () => {
    const { spy } = setup({ extra: { "DELETE /assets/1": () => json({ ...a1, is_archived: true }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Archivar Laptop Ventas" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("su historial se conservan");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(hasCall(spy, "DELETE", "/assets/1")).toBe(false);

    await userEvent.click(screen.getByRole("button", { name: "Archivar Laptop Ventas" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archivar" }));
    await vi.waitFor(() => expect(hasCall(spy, "DELETE", "/assets/1")).toBe(true));
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("restaura un activo archivado sin confirmación", async () => {
    const archived = mkAsset({ is_archived: true });
    const { spy } = setup({
      list: (p) => (p.get("archived") === "true" ? page([archived]) : page([a1])),
      extra: { "POST /assets/1/restore": () => json({ ...archived, is_archived: false }) },
    });
    await screen.findByRole("link", { name: "Laptop Ventas" });
    await userEvent.click(screen.getByLabelText("Ver archivados"));
    await userEvent.click(await screen.findByRole("button", { name: "Restaurar Laptop Ventas" }));
    await vi.waitFor(() => expect(hasCall(spy, "POST", "/assets/1/restore")).toBe(true));
    expect(screen.queryByRole("button", { name: /Editar/ })).not.toBeInTheDocument();
  });
});
