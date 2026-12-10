import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, json, mkAudit, mockApi, renderApp, viewer } from "../../test/helpers";
import type { AuditEntry } from "../../services/audit";
import type { Page } from "../../services/monitors";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const page = (items: AuditEntry[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 20) : 0): Page<AuditEntry> => ({ items, total, page: pageNo, page_size: 20, pages });
const entries = [
  mkAudit(),
  mkAudit({ id: 2, user_id: null, user_name: null, user_email: null, action: "monitor_status_changed", action_label: "Cambio de estado de un monitor", entity_type: "monitor", entity_id: "7", details: { from: "ONLINE", to: "OFFLINE" } }),
  mkAudit({ id: 3, action: "login_success", action_label: "Inicio de sesión", entity_type: null, entity_id: null, details: null }),
];

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(opts: { user?: User; list?: (p: URLSearchParams) => Page<AuditEntry>; extra?: Record<string, Handler> } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const calls: URLSearchParams[] = [];
  mockApi({
    "GET /auth/me": () => json(opts.user ?? admin),
    "GET /audit": (_, p) => { calls.push(p!); return json(opts.list ? opts.list(p!) : page(entries)); },
    "GET /audit/filters": () => json({ actions: [{ value: "asset_created", label: "Activo creado" }, { value: "login_success", label: "Inicio de sesión" }], entity_types: ["asset", "monitor"] }),
    "GET /users": () => json([admin, tech]),
    ...opts.extra,
  });
  renderApp("/audit");
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Auditoría", () => {
  it("solo los administradores pueden entrar", async () => {
    for (const user of [tech, viewer]) {
      setup({ user });
      expect(await screen.findByRole("alert")).toHaveTextContent("Acceso denegado");
      expect(screen.queryByRole("table")).not.toBeInTheDocument();
      vi.restoreAllMocks();
      sessionStorage.clear();
    }
  });

  it("muestra usuario, acción legible, entidad y detalles; las acciones del sistema se identifican", async () => {
    setup();
    const rows = within(await screen.findByRole("table")).getAllByRole("row").slice(1).map((r) => within(r));
    expect(rows[0].getByText("Ana Admin")).toBeInTheDocument();
    expect(rows[0].getByText("admin@example.com")).toBeInTheDocument();
    expect(rows[0].getByText("Activo creado")).toBeInTheDocument();
    expect(rows[0].getByText("asset #12")).toBeInTheDocument();
    expect(rows[0].getByText(/"inventory_code": "PC-1"/)).toBeInTheDocument();
    expect(rows[1].getByText("Sistema")).toBeInTheDocument();
    expect(rows[1].getByText("Cambio de estado de un monitor")).toBeInTheDocument();
    expect(rows[2].getByText("Inicio de sesión")).toBeInTheDocument();
    expect(rows[2].queryByText("Ver detalles")).not.toBeInTheDocument(); // sin detalles
    expect(screen.getByText(/Nunca incluye contraseñas ni tokens/)).toBeInTheDocument();
  });

  it("los filtros (usuario, sistema, acción, entidad, período) se envían a la API", async () => {
    const { calls } = setup();
    await screen.findByRole("table");
    expect(Math.abs(Date.parse(calls[0].get("since")!) - (Date.now() - 7 * 86_400_000))).toBeLessThan(10_000); // 7 días por defecto
    await userEvent.selectOptions(await screen.findByLabelText("Usuario"), "system");
    await vi.waitFor(() => expect(calls.at(-1)!.get("system")).toBe("true"));
    expect(calls.at(-1)!.get("user_id")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Usuario"), "5");
    await vi.waitFor(() => expect(calls.at(-1)!.get("user_id")).toBe("5"));
    expect(calls.at(-1)!.get("system")).toBeNull();
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Acción" }), "login_success");
    await vi.waitFor(() => expect(calls.at(-1)!.get("action")).toBe("login_success"));
    await userEvent.selectOptions(screen.getByLabelText("Entidad"), "monitor");
    await vi.waitFor(() => expect(calls.at(-1)!.get("entity_type")).toBe("monitor"));
    await userEvent.selectOptions(screen.getByLabelText("Período"), "all");
    await vi.waitFor(() => expect(calls.at(-1)!.get("since")).toBeNull());
    expect(calls.at(-1)!.get("page")).toBe("1");
  });

  it("estados vacíos y limpiar filtros", async () => {
    const { calls } = setup({ list: (p) => (p.get("action") ? page([]) : page([mkAudit()])) });
    await screen.findByRole("table");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Acción" }), "login_success");
    expect(await screen.findByText("Sin registros para los filtros aplicados")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(calls.at(-1)!.get("action")).toBeNull();
  });

  it("error de carga con reintento", async () => {
    let n = 0;
    setup({ extra: { "GET /audit": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page(entries))) } });
    expect(await screen.findByText(/No se pudo cargar la auditoría: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });

  it("pagina", async () => {
    const twenty = Array.from({ length: 20 }, (_, i) => mkAudit({ id: 100 + i, action_label: `Acción ${i}` }));
    const { calls } = setup({ list: (p) => (p.get("page") === "2" ? page([mkAudit({ id: 300, action_label: "Acción final" })], 21, 2, 2) : page(twenty, 21, 1, 2)) });
    expect(await screen.findByText("Mostrando 1–20 de 21")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByText("Acción final")).toBeInTheDocument();
    expect(calls.at(-1)!.get("page")).toBe("2");
  });
});
