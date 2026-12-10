import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, emptySummary, json, mkMonitor, mkResult, mockApi, renderApp, viewer } from "../test/helpers";

function setup(unread: number, path = "/", user = admin) {
  sessionStorage.setItem("pyops.token", "tok");
  mockApi({
    "GET /auth/me": () => json(user),
    "GET /health": () => json({ status: "ok", database: "ok", environment: "test" }),
    "GET /dashboard/summary": () => json(emptySummary),
    "GET /alerts/unread-count": () => json({ unread }),
    "GET /monitors/1": () => json(mkMonitor()),
    "GET /monitors/1/stats": () => json({ window_hours: 24, checks: 0, availability_percent: null, avg_response_ms: null }),
    "GET /monitors/1/history": () => json({ items: [mkResult()], total: 1, page: 1, page_size: 20, pages: 1 }),
  });
  renderApp(path);
}

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Notificaciones internas y navegación", () => {
  it("muestra el número de alertas sin leer junto a Alertas", async () => {
    setup(5);
    expect(await screen.findByLabelText("5 alertas sin leer")).toHaveTextContent("5");
    expect(screen.getByRole("link", { name: /Alertas/ })).toHaveAttribute("href", "/alerts");
  });

  it("no muestra insignia cuando no hay alertas sin leer y limita a 99+", async () => {
    setup(0);
    await screen.findByRole("link", { name: /Alertas/ });
    expect(screen.queryByLabelText(/alertas sin leer/)).not.toBeInTheDocument();
  });

  it("limita a 99+ cuando hay muchas", async () => {
    setup(250);
    expect(await screen.findByLabelText("250 alertas sin leer")).toHaveTextContent("99+");
  });

  it("el menú incluye Historial, Eventos y Alertas con sus rutas reales", async () => {
    setup(0);
    expect(await screen.findByRole("link", { name: "Historial" })).toHaveAttribute("href", "/history");
    expect(screen.getByRole("link", { name: "Eventos" })).toHaveAttribute("href", "/events");
  });

  it("el detalle del monitor enlaza a sus eventos e historial", async () => {
    setup(0, "/monitors/1");
    expect(await screen.findByRole("link", { name: "Ver eventos de este monitor" })).toHaveAttribute("href", "/events?monitor_id=1");
    expect(screen.getByRole("link", { name: "Ver historial completo" })).toHaveAttribute("href", "/history?monitor_id=1");
  });

  it("Auditoría y Usuarios solo aparecen en el menú del administrador", async () => {
    setup(0);
    expect(await screen.findByRole("link", { name: "Auditoría" })).toHaveAttribute("href", "/audit");
    expect(screen.getByRole("link", { name: "Usuarios" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Automatizaciones" })).toHaveAttribute("href", "/automations");
  });

  it("un usuario de consulta no ve Auditoría ni Usuarios, pero sí Automatizaciones", async () => {
    setup(0, "/", viewer);
    await screen.findByRole("link", { name: "Automatizaciones" });
    expect(screen.queryByRole("link", { name: "Auditoría" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Usuarios" })).not.toBeInTheDocument();
  });
});

describe("Menú móvil", () => {
  it("el botón ☰ abre el menú, Escape lo cierra y devuelve el foco", async () => {
    const userEvent = (await import("@testing-library/user-event")).default;
    setup(0);
    const open = await screen.findByRole("button", { name: "Abrir menú" });
    expect(open).toHaveAttribute("aria-expanded", "false");
    expect(open).toHaveAttribute("aria-controls", "main-menu");
    await userEvent.click(open);
    expect(open).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("main-menu")).toHaveClass("translate-x-0");
    await userEvent.keyboard("{Escape}");
    expect(open).toHaveAttribute("aria-expanded", "false");
    expect(document.getElementById("main-menu")).toHaveClass("-translate-x-full", "invisible");
    expect(open).toHaveFocus();
  });

  it("al navegar desde el menú se cierra solo", async () => {
    const userEvent = (await import("@testing-library/user-event")).default;
    setup(0);
    await userEvent.click(await screen.findByRole("button", { name: "Abrir menú" }));
    await userEvent.click(screen.getByRole("link", { name: "Historial" }));
    expect(screen.getByRole("button", { name: "Abrir menú" })).toHaveAttribute("aria-expanded", "false");
  });

  it("el botón ✕ cierra el menú", async () => {
    const userEvent = (await import("@testing-library/user-event")).default;
    setup(0);
    await userEvent.click(await screen.findByRole("button", { name: "Abrir menú" }));
    await userEvent.click(screen.getByRole("button", { name: "Cerrar menú" }));
    expect(screen.getByRole("button", { name: "Abrir menú" })).toHaveAttribute("aria-expanded", "false");
  });

  it("en la cabecera móvil hay acceso directo a las alertas sin leer", async () => {
    setup(3);
    expect(await screen.findByRole("link", { name: "Ver 3 alertas sin leer" })).toHaveAttribute("href", "/alerts");
  });
});
