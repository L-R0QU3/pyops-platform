import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, json, mockApi, renderApp } from "../../test/helpers";
import type { User } from "../../services/auth";

const other: User = { id: 2, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const inactive: User = { id: 3, email: "off@example.com", full_name: "Inés Inactiva", role: "viewer", is_active: false };

function setup(extra: Record<string, (init?: RequestInit) => Response> = {}, initial: User[] = [admin, other, inactive]) {
  sessionStorage.setItem("pyops.token", "tok");
  const users = [...initial];
  const spy = mockApi({ "GET /auth/me": () => json(admin), "GET /users": () => json(users), ...extra });
  renderApp("/users");
  return { users, spy };
}
const bodyOf = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) => {
  const call = spy.mock.calls.find(([url, init]) => String(url).endsWith(suffix) && init?.method === method);
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
};

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Usuarios", () => {
  it("lista usuarios y bloquea desactivarse a uno mismo", async () => {
    setup();
    expect(await screen.findByText("Tomás Técnico")).toBeInTheDocument();
    expect(screen.getByText("Inés Inactiva")).toBeInTheDocument();
    expect(screen.getByText("(tú)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Desactivar Ana Admin" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Desactivar Tomás Técnico" })).toBeEnabled();
  });

  it("valida el formulario de alta sin llamar a la API", async () => {
    const { spy } = setup();
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo usuario/ }));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(screen.getByText("Ingresa un correo válido")).toBeInTheDocument();
    expect(screen.getByText("Ingresa el nombre completo")).toBeInTheDocument();
    expect(screen.getByText("Ingresa una contraseña")).toBeInTheDocument();
    expect(spy.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });

  it("crea un usuario, cierra el diálogo y refresca la lista", async () => {
    const created: User = { id: 4, email: "nuevo@example.com", full_name: "Nora Nueva", role: "viewer", is_active: true };
    const { users, spy } = setup({
      "POST /users": () => {
        users.push(created);
        return json(created, 201);
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo usuario/ }));
    await userEvent.type(screen.getByLabelText("Correo"), "nuevo@example.com");
    await userEvent.type(screen.getByLabelText("Nombre completo"), "Nora Nueva");
    await userEvent.type(screen.getByLabelText("Contraseña"), "ClaveSegura123");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Nora Nueva")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(bodyOf(spy, "POST", "/users")).toEqual({
      email: "nuevo@example.com", full_name: "Nora Nueva", password: "ClaveSegura123", role: "viewer",
    });
  });

  it("muestra el error del backend y mantiene el diálogo abierto", async () => {
    setup({ "POST /users": () => json({ detail: "Ya existe un usuario con ese correo" }, 409) });
    await userEvent.click(await screen.findByRole("button", { name: /Nuevo usuario/ }));
    await userEvent.type(screen.getByLabelText("Correo"), "tec@example.com");
    await userEvent.type(screen.getByLabelText("Nombre completo"), "Duplicado");
    await userEvent.type(screen.getByLabelText("Contraseña"), "ClaveSegura123");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ya existe un usuario con ese correo");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("pide confirmación antes de desactivar y permite cancelar", async () => {
    const { spy } = setup({ "PATCH /users/2": () => json({ ...other, is_active: false }) });
    await userEvent.click(await screen.findByRole("button", { name: "Desactivar Tomás Técnico" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("perderá el acceso de inmediato");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(bodyOf(spy, "PATCH", "/users/2")).toBeUndefined();

    await userEvent.click(screen.getByRole("button", { name: "Desactivar Tomás Técnico" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Desactivar" }));
    await vi.waitFor(() => expect(bodyOf(spy, "PATCH", "/users/2")).toEqual({ is_active: false }));
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("reactiva un usuario inactivo sin confirmación", async () => {
    const { spy } = setup({ "PATCH /users/3": () => json({ ...inactive, is_active: true }) });
    await userEvent.click(await screen.findByRole("button", { name: "Activar Inés Inactiva" }));
    await vi.waitFor(() => expect(bodyOf(spy, "PATCH", "/users/3")).toEqual({ is_active: true }));
  });

  it("edita nombre y rol de otro usuario; en el propio no permite cambiar el rol", async () => {
    const { spy } = setup({ "PATCH /users/2": () => json({ ...other, role: "admin" }) });
    await userEvent.click(await screen.findByRole("button", { name: "Editar Tomás Técnico" }));
    await userEvent.selectOptions(screen.getByLabelText("Rol"), "admin");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await vi.waitFor(() => expect(bodyOf(spy, "PATCH", "/users/2")).toEqual({ full_name: "Tomás Técnico", role: "admin" }));

    await userEvent.click(await screen.findByRole("button", { name: "Editar Ana Admin" }));
    expect(screen.getByLabelText("Rol")).toBeDisabled();
  });

  it("muestra error al cargar la lista", async () => {
    setup({ "GET /users": () => json({ detail: "Error interno" }, 500) });
    expect(await screen.findByText(/No se pudieron cargar los usuarios: Error interno/)).toBeInTheDocument();
  });
});
