import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mkAsset, mockApi, renderApp, viewer } from "../../test/helpers";
import type { AssetHistoryEntry } from "../../services/assets";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const history: AssetHistoryEntry[] = [
  { id: 3, action: "asset_updated", user_id: 5, user_name: "Tomás Técnico", created_at: "2026-11-10T10:00:00Z",
    details: { changes: { location: { from: "Oficina 1", to: "Bodega" }, status: { from: "active", to: "in_repair" }, notes: { from: null, to: "Revisar" } } } },
  { id: 1, action: "asset_created", user_id: 5, user_name: "Tomás Técnico", created_at: "2026-11-01T10:00:00Z", details: { name: "Laptop Ventas" } },
];

function setup(user: User, asset = mkAsset(), extra: Record<string, () => Response> = {}, path = "/assets/1") {
  sessionStorage.setItem("pyops.token", "tok");
  const spy = mockApi({
    "GET /auth/me": () => json(user),
    "GET /assets/1": () => json(asset),
    "GET /assets/1/history": () => json(history),
    "GET /assets/types": () => json(["Laptop"]),
    ...extra,
  });
  renderApp(path);
  return spy;
}
afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Activos — detalle", () => {
  it("muestra los datos y el historial con los cambios legibles", async () => {
    setup(tech, mkAsset({ serial_number: "SN-123", notes: "Equipo de ventas" }));
    expect(await screen.findByRole("heading", { name: "Laptop Ventas" })).toBeInTheDocument();
    expect(screen.getByText("SN-123")).toBeInTheDocument();
    expect(screen.getByText("Equipo de ventas")).toBeInTheDocument();
    expect(await screen.findByText("Modificado")).toBeInTheDocument();
    expect(screen.getByText("Creado", { selector: "span.font-medium" })).toBeInTheDocument();
    expect(screen.getByText("Ubicación: Oficina 1 → Bodega")).toBeInTheDocument();
    expect(screen.getByText("Estado: Activo → En reparación")).toBeInTheDocument();
    expect(screen.getByText("Observaciones: — → Revisar")).toBeInTheDocument();
  });

  it("un usuario de consulta no ve acciones", async () => {
    setup(viewer);
    await screen.findByRole("heading", { name: "Laptop Ventas" });
    expect(screen.queryByRole("button", { name: "Editar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Archivar" })).not.toBeInTheDocument();
  });

  it("archiva con confirmación desde el detalle", async () => {
    const spy = setup(tech, mkAsset(), { "DELETE /assets/1": () => json(mkAsset({ is_archived: true })) });
    await userEvent.click(await screen.findByRole("button", { name: "Archivar" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archivar" }));
    await vi.waitFor(() => expect(spy.mock.calls.some(([u, i]) => String(u).endsWith("/assets/1") && i?.method === "DELETE")).toBe(true));
  });

  it("un activo archivado muestra el aviso y solo permite restaurar", async () => {
    setup(tech, mkAsset({ is_archived: true }));
    expect(await screen.findByText("Archivado")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restaurar" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Editar" })).not.toBeInTheDocument();
  });

  it("muestra el error cuando el activo no existe", async () => {
    setup(tech, mkAsset(), { "GET /assets/1": () => json({ detail: "Activo no encontrado" }, 404) });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Activo no disponible");
    expect(alert).toHaveTextContent("Activo no encontrado");
    expect(within(alert).getByRole("link", { name: "Volver a Activos TI" })).toBeInTheDocument();
  });

  it("rechaza un identificador inválido sin llamar a la API de activos", async () => {
    const spy = setup(tech, mkAsset(), {}, "/assets/abc");
    expect(await screen.findByText("Identificador de activo inválido")).toBeInTheDocument();
    expect(spy.mock.calls.some(([u]) => String(u).includes("/assets/"))).toBe(false);
  });
});
