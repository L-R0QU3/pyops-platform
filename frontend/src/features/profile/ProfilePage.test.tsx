import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, json, mockApi, renderApp, viewer } from "../../test/helpers";

const health = { "GET /health": () => json({ status: "ok", database: "ok", environment: "test" }) };

function setup(routes: Parameters<typeof mockApi>[0] = {}, user = viewer, path = "/profile") {
  sessionStorage.setItem("pyops.token", "tok");
  const spy = mockApi({ "GET /auth/me": () => json(user), ...health, ...routes });
  renderApp(path);
  return spy;
}
const bodyOf = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) => {
  const call = spy.mock.calls.find(([url, init]) => String(url).endsWith(suffix) && init?.method === method);
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
};
const calls = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) =>
  spy.mock.calls.filter(([url, init]) => String(url).endsWith(suffix) && init?.method === method).length;

async function fillPassword(current: string, next: string, confirm = next) {
  if (current) await userEvent.type(screen.getByLabelText("Contraseña actual"), current);
  if (next) await userEvent.type(screen.getByLabelText("Nueva contraseña"), next);
  if (confirm) await userEvent.type(screen.getByLabelText("Repite la nueva contraseña"), confirm);
  await userEvent.click(screen.getByRole("button", { name: "Cambiar contraseña" }));
}

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Mi perfil", () => {
  it("el menú muestra «Mi perfil» (ya no hay «Configuración») y /settings redirige", async () => {
    setup({}, viewer, "/settings");
    expect(await screen.findByRole("heading", { name: "Mi perfil" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Mi perfil" })).toHaveAttribute("href", "/profile");
    expect(screen.queryByRole("link", { name: /Configuración/ })).not.toBeInTheDocument();
  });

  it("muestra correo y rol, y guarda el nombre", async () => {
    const spy = setup({ "PATCH /auth/me": () => json({ ...viewer, full_name: "Vic Nuevo" }) });
    const data = await screen.findByRole("form", { name: "Mis datos" });
    expect(within(data).getByText("v@example.com")).toBeInTheDocument();
    expect(within(data).getByText("Consulta")).toBeInTheDocument();
    const name = screen.getByLabelText("Nombre completo");
    await userEvent.clear(name);
    await userEvent.type(name, "  Vic Nuevo ");
    await userEvent.click(screen.getByRole("button", { name: "Guardar datos" }));
    expect(await screen.findByText("Datos guardados.")).toBeInTheDocument();
    expect(bodyOf(spy, "PATCH", "/auth/me")).toEqual({ full_name: "Vic Nuevo" });
    expect(screen.getByText(/Vic Nuevo ·/)).toBeInTheDocument(); // la cabecera se actualiza
  });

  it("valida el nombre sin llamar a la API", async () => {
    const spy = setup();
    const name = await screen.findByLabelText("Nombre completo");
    await userEvent.clear(name);
    await userEvent.type(name, "a");
    await userEvent.click(screen.getByRole("button", { name: "Guardar datos" }));
    expect(screen.getByText(/mínimo 2 caracteres/)).toBeInTheDocument();
    expect(calls(spy, "PATCH", "/auth/me")).toBe(0);
  });

  it("valida la nueva contraseña con las reglas del backend sin llamar a la API", async () => {
    const spy = setup();
    await screen.findByRole("heading", { name: "Mi perfil" });
    await fillPassword("", "corta", "otra");
    expect(screen.getByText("Ingresa tu contraseña actual")).toBeInTheDocument();
    expect(screen.getByText("Debe tener al menos 10 caracteres")).toBeInTheDocument();
    expect(screen.getByText("Las contraseñas no coinciden")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Nueva contraseña"));
    await userEvent.clear(screen.getByLabelText("Repite la nueva contraseña"));
    await fillPassword("Actual123x", "solominusculas1");
    expect(screen.getByText("Debe combinar mayúsculas, minúsculas y números")).toBeInTheDocument();
    expect(calls(spy, "POST", "/auth/me/password")).toBe(0);
  });

  it("cambia la contraseña, guarda el token nuevo y sigue dentro", async () => {
    const spy = setup({
      "POST /auth/me/password": () => json({ access_token: "nuevo", token_type: "bearer", expires_in: 3600, user: viewer }),
    });
    await screen.findByRole("heading", { name: "Mi perfil" });
    await fillPassword("ClaveActual1", "NuevaClave456");
    expect(await screen.findByText(/Contraseña actualizada. Se cerraron tus otras sesiones./)).toBeInTheDocument();
    expect(bodyOf(spy, "POST", "/auth/me/password")).toEqual({ current_password: "ClaveActual1", new_password: "NuevaClave456" });
    expect(sessionStorage.getItem("pyops.token")).toBe("nuevo");
    expect(screen.getByLabelText("Contraseña actual")).toHaveValue("");
    expect(screen.getByRole("heading", { name: "Mi perfil" })).toBeInTheDocument();
  });

  it("contraseña actual incorrecta: muestra el error y NO cierra la sesión", async () => {
    setup({ "POST /auth/me/password": () => json({ detail: "La contraseña actual no es correcta" }, 400) });
    await screen.findByRole("heading", { name: "Mi perfil" });
    await fillPassword("Mala1234567", "NuevaClave456");
    expect(await screen.findByRole("alert")).toHaveTextContent("La contraseña actual no es correcta");
    expect(sessionStorage.getItem("pyops.token")).toBe("tok");
  });

  it("muestra el bloqueo temporal (429)", async () => {
    setup({ "POST /auth/me/password": () => json({ detail: "Demasiados intentos fallidos. Inténtalo de nuevo en 15 minuto(s)." }, 429) });
    await screen.findByRole("heading", { name: "Mi perfil" });
    await fillPassword("Mala1234567", "NuevaClave456");
    expect(await screen.findByRole("alert")).toHaveTextContent("Demasiados intentos");
  });

  it("en Usuarios, el administrador no ve el campo de contraseña al editarse a sí mismo", async () => {
    setup({ "GET /users": () => json([admin]) }, admin, "/users");
    await userEvent.click(await screen.findByRole("button", { name: "Editar Ana Admin" }));
    expect(screen.queryByLabelText(/Nueva contraseña/)).not.toBeInTheDocument();
    expect(screen.getByText(/Tu propia contraseña se cambia en «Mi perfil»/)).toBeInTheDocument();
  });
});
