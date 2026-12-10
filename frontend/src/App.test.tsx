import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, emptySummary, json, mockApi, renderApp, viewer } from "./test/helpers";

const health = {
  "GET /health": () => json({ status: "ok", database: "ok", environment: "test" }),
  "GET /dashboard/summary": () => json(emptySummary),
};

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});


/** La página /login es la landing: el formulario vive en un diálogo que se abre con «Iniciar sesión». */
async function openLogin() {
  renderApp("/login");
  await userEvent.click((await screen.findAllByRole("button", { name: "Iniciar sesión" }))[0]);
  expect(screen.getByRole("dialog", { name: "Iniciar sesión" })).toBeInTheDocument();
}

describe("protección de rutas", () => {
  it("redirige al login si no hay sesión, sin llamar a la API", async () => {
    const spy = mockApi({});
    renderApp("/monitors");
    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled();
  });

  it("muestra la app con una sesión válida guardada", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(admin), ...health });
    renderApp("/");
    expect(await screen.findByText(/Base de datos: ok/)).toBeInTheDocument();
    expect(screen.getByText(/Ana Admin/)).toBeInTheDocument();
  });

  it("un token expirado o inválido limpia la sesión y vuelve al login", async () => {
    sessionStorage.setItem("pyops.token", "vencido");
    mockApi({ "GET /auth/me": () => json({ detail: "Credenciales inválidas o sesión expirada" }, 401) });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(sessionStorage.getItem("pyops.token")).toBeNull();
  });

  it("el administrador ve Usuarios; un usuario de consulta no y recibe acceso denegado", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(viewer), ...health });
    renderApp("/users");
    expect(await screen.findByRole("alert")).toHaveTextContent("Acceso denegado");
    expect(screen.queryByRole("link", { name: /Usuarios/ })).not.toBeInTheDocument();
  });

  it("el administrador accede a Usuarios", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(admin) });
    renderApp("/users");
    expect(await screen.findByRole("heading", { name: "Usuarios" })).toBeInTheDocument();
  });
});

describe("login", () => {
  it("valida el formulario en el cliente y no llama a la API", async () => {
    const spy = mockApi({});
    await openLogin();
    await userEvent.type(await screen.findByLabelText("Correo"), "no-es-correo");
    await userEvent.click(screen.getByRole("button", { name: /Ingresar/ }));
    expect(screen.getByText("Ingresa un correo válido")).toBeInTheDocument();
    expect(screen.getByText("Ingresa tu contraseña")).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled();
  });

  it("inicia sesión, guarda el token y entra al dashboard", async () => {
    const spy = mockApi({
      "POST /auth/login": () => json({ access_token: "abc", token_type: "bearer", expires_in: 3600, user: admin }),
      ...health,
    });
    await openLogin();
    await userEvent.type(await screen.findByLabelText("Correo"), "admin@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña"), "ClaveSegura123");
    await userEvent.click(screen.getByRole("button", { name: /Ingresar/ }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(sessionStorage.getItem("pyops.token")).toBe("abc");
    const loginCall = spy.mock.calls.find(([url]) => String(url).endsWith("/auth/login"))!;
    expect(JSON.parse(String(loginCall[1]?.body))).toEqual({ email: "admin@example.com", password: "ClaveSegura123" });
  });

  it("vuelve a la ruta que se intentó abrir antes de iniciar sesión", async () => {
    mockApi({
      "POST /auth/login": () => json({ access_token: "abc", token_type: "bearer", expires_in: 3600, user: admin }),
    });
    renderApp("/monitors");
    await userEvent.type(await screen.findByLabelText("Correo"), "admin@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña"), "x");
    await userEvent.click(screen.getByRole("button", { name: /Ingresar/ }));
    expect(await screen.findByRole("heading", { name: "Monitoreo" })).toBeInTheDocument();
  });

  it("muestra el error de la API y no guarda token", async () => {
    mockApi({ "POST /auth/login": () => json({ detail: "Correo o contraseña incorrectos" }, 401) });
    await openLogin();
    await userEvent.type(await screen.findByLabelText("Correo"), "admin@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña"), "mala");
    await userEvent.click(screen.getByRole("button", { name: /Ingresar/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Correo o contraseña incorrectos");
    expect(sessionStorage.getItem("pyops.token")).toBeNull();
    expect(screen.getByRole("button", { name: /Ingresar/ })).toBeEnabled();
  });

  it("cerrar sesión revoca el token en el servidor, lo borra y vuelve al login", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    const fetchSpy = mockApi({ "GET /auth/me": () => json(admin), "POST /auth/logout": () => new Response(null, { status: 204 }), ...health });
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: /Cerrar sesión/ }));
    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(sessionStorage.getItem("pyops.token")).toBeNull();
    const call = fetchSpy.mock.calls.find(([url, init]) => String(url).endsWith("/auth/logout") && init?.method === "POST");
    expect(call).toBeDefined();
    expect(new Headers(call![1]?.headers).get("Authorization")).toBe("Bearer tok");
  });

  it("cerrar sesión funciona aunque el servidor no responda", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(admin), "POST /auth/logout": () => new Response("x", { status: 500 }), ...health });
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: /Cerrar sesión/ }));
    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(sessionStorage.getItem("pyops.token")).toBeNull();
  });

  it("muestra el aviso de bloqueo temporal (429) del login", async () => {
    mockApi({
      "POST /auth/login": () =>
        json({ detail: "Demasiados intentos de inicio de sesión. Inténtalo de nuevo en 15 minuto(s)." }, 429),
    });
    await openLogin();
    await userEvent.type(await screen.findByLabelText("Correo"), "admin@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña"), "x");
    await userEvent.click(screen.getByRole("button", { name: /Ingresar/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Demasiados intentos");
    expect(sessionStorage.getItem("pyops.token")).toBeNull();
  });
});

describe("app autenticada", () => {
  it("un 401 en cualquier petición cierra la sesión", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({
      "GET /auth/me": () => json(admin),
      "GET /health": () => json({ detail: "sesión expirada" }, 401),
      "GET /dashboard/summary": () => json(emptySummary),
    });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    await waitFor(() => expect(sessionStorage.getItem("pyops.token")).toBeNull());
  });

  it("muestra un error cuando la API falla", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(admin), "GET /health": () => new Response("x", { status: 500 }), "GET /dashboard/summary": () => json(emptySummary) });
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent(/500/);
  });

  it("navega entre secciones", async () => {
    sessionStorage.setItem("pyops.token", "tok");
    mockApi({ "GET /auth/me": () => json(admin), ...health });
    renderApp("/");
    await userEvent.click(await screen.findByRole("link", { name: /Monitoreo/ }));
    expect(screen.getByRole("heading", { name: "Monitoreo" })).toBeInTheDocument();
  });
});
