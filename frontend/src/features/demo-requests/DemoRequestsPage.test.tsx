import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, json, mockApi, renderApp, viewer } from "../../test/helpers";

const health = { "GET /health": () => json({ status: "ok", database: "ok", environment: "test" }) };
const req = (over = {}) => ({
  id: 7, name: "Paula Díaz", email: "paula@empresa.cl", company: "Logística Sur", message: "Somos 4 en TI.",
  ip_address: "203.0.113.10", is_handled: false, handled_at: null, created_at: "2026-12-10T12:00:00Z", ...over,
});
const page = (items: unknown[], pending = items.length) => ({ items, total: items.length, pending, page: 1, page_size: 20, pages: items.length ? 1 : 0 });

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Solicitudes de demo (admin)", () => {
  it("lista las pendientes con enlace de correo y permite marcarlas como atendidas", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    let handled = false;
    const spy = mockApi({
      "GET /auth/me": () => json(admin), ...health,
      "GET /demo-requests": () => json(page(handled ? [] : [req()])),
      "PATCH /demo-requests/7": () => { handled = true; return json(req({ is_handled: true, handled_at: "2026-12-10T13:00:00Z" })); },
    });
    renderApp("/demo-requests");
    expect(await screen.findByText("Paula Díaz")).toBeInTheDocument();
    expect(screen.getByText(/de Logística Sur/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "paula@empresa.cl" })).toHaveAttribute("href", expect.stringContaining("mailto:paula@empresa.cl"));
    expect(screen.getByText(/1 pendiente\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Marcar como atendida la solicitud de Paula Díaz" }));
    expect(await screen.findByText("No hay solicitudes pendientes")).toBeInTheDocument();
    const patch = spy.mock.calls.find(([u, i]) => String(u).endsWith("/demo-requests/7") && i?.method === "PATCH");
    expect(JSON.parse(String(patch![1]?.body))).toEqual({ is_handled: true });
    const first = spy.mock.calls.find(([u]) => String(u).includes("/demo-requests?"));
    expect(String(first![0])).toContain("handled=false");
  });

  it("el filtro «Todas» no envía el parámetro handled", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    const spy = mockApi({ "GET /auth/me": () => json(admin), ...health, "GET /demo-requests": () => json(page([])) });
    renderApp("/demo-requests");
    await userEvent.selectOptions(await screen.findByLabelText("Estado"), "");
    await vi.waitFor(() => {
      const urls = spy.mock.calls.map(([u]) => String(u)).filter((u) => u.includes("/demo-requests?"));
      expect(urls.at(-1)).not.toContain("handled");
    });
  });

  it("solo administradores: el menú y la ruta no existen para otros roles", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(viewer), ...health });
    renderApp("/demo-requests");
    await screen.findByRole("link", { name: "Dashboard" });
    expect(screen.queryByRole("link", { name: "Solicitudes de demo" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Solicitudes de demo" })).not.toBeInTheDocument();
  });
});
