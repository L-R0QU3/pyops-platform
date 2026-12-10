import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, json, mockApi, renderApp } from "../test/helpers";

const health = { "GET /health": () => json({ status: "ok", database: "ok", environment: "test" }) };

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
  localStorage.clear();
  document.documentElement.classList.remove("dark");
});

const lastBody = (spy: ReturnType<typeof mockApi>, suffix: string) => {
  const call = [...spy.mock.calls].reverse().find(([url, init]) => String(url).endsWith(suffix) && init?.method === "POST");
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
};

async function fillDemo(name: string, email: string, message: string, company = "") {
  if (name) await userEvent.type(screen.getByLabelText("Nombre"), name);
  if (email) await userEvent.type(screen.getByLabelText("Email corporativo"), email);
  if (company) await userEvent.type(screen.getByLabelText(/Empresa/), company);
  if (message) await userEvent.type(screen.getByLabelText("Mensaje"), message);
  await userEvent.click(screen.getByRole("button", { name: "Solicitar demo" }));
}

describe("Landing pública", () => {
  it("muestra el hero, las funciones y el formulario de demo sin abrir el login", async () => {
    mockApi({});
    renderApp("/login");
    expect(await screen.findByRole("heading", { level: 1, name: /Sabe qué se cayó/ })).toBeInTheDocument();
    expect(screen.getByText(/monitoreo inteligente para equipos de TI/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Vista previa del tablero/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Lo que hoy revisas a mano/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Email corporativo")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("el login se abre en un diálogo y se cierra con Escape o con ✕", async () => {
    mockApi({});
    renderApp("/login");
    const [open] = await screen.findAllByRole("button", { name: "Iniciar sesión" });
    await userEvent.click(open);
    const dialog = screen.getByRole("dialog", { name: "Iniciar sesión" });
    expect(within(dialog).getByLabelText("Correo")).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await userEvent.click(open);
    await userEvent.click(screen.getByRole("button", { name: "Cerrar" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("si llega desde una página protegida, el login se abre solo y vuelve a esa página", async () => {
    mockApi({
      "POST /auth/login": () => json({ access_token: "tok", token_type: "bearer", expires_in: 3600, user: admin }),
      "GET /auth/me": () => json(admin),
      "GET /users": () => json([admin]),
      ...health,
    });
    renderApp("/users");
    const dialog = await screen.findByRole("dialog", { name: "Iniciar sesión" });
    await userEvent.type(within(dialog).getByLabelText("Correo"), "admin@example.com");
    await userEvent.type(within(dialog).getByLabelText("Contraseña"), "ClaveSegura123");
    await userEvent.click(within(dialog).getByRole("button", { name: /Ingresar/ }));
    expect(await screen.findByRole("heading", { name: "Usuarios" })).toBeInTheDocument();
  });

  it("valida la solicitud de demo sin llamar a la API", async () => {
    const spy = mockApi({});
    renderApp("/login");
    await screen.findByLabelText("Nombre");
    await fillDemo("A", "no-es-correo", "corto");
    expect(screen.getByText("Ingresa tu nombre")).toBeInTheDocument();
    expect(screen.getByText("Ingresa un correo válido")).toBeInTheDocument();
    expect(screen.getByText(/mínimo 10 caracteres/)).toBeInTheDocument();
    expect(lastBody(spy, "/demo-requests")).toBeUndefined();
  });

  it("envía la solicitud al backend y muestra la confirmación", async () => {
    const spy = mockApi({ "POST /demo-requests": () => json({ message: "¡Gracias! Te escribiremos pronto." }, 201) });
    renderApp("/login");
    await screen.findByLabelText("Nombre");
    await fillDemo("Paula Díaz", "paula@empresa.cl", "Queremos monitorear 30 servicios.", "Logística Sur");
    expect(await screen.findByRole("status")).toHaveTextContent("¡Gracias! Te escribiremos pronto.");
    expect(lastBody(spy, "/demo-requests")).toEqual({
      name: "Paula Díaz", email: "paula@empresa.cl", company: "Logística Sur", message: "Queremos monitorear 30 servicios.",
    });
    expect(sessionStorage.getItem("pyops.token")).toBeNull(); // no requiere ni crea sesión
  });

  it("empresa vacía no se envía y los errores del servidor se muestran", async () => {
    const spy = mockApi({ "POST /demo-requests": () => json({ detail: "Recibimos demasiadas solicitudes. Inténtalo de nuevo en una hora." }, 429) });
    renderApp("/login");
    await screen.findByLabelText("Nombre");
    await fillDemo("Paula", "paula@empresa.cl", "Mensaje suficientemente largo");
    expect(await screen.findByRole("alert")).toHaveTextContent("demasiadas solicitudes");
    expect(lastBody(spy, "/demo-requests")).not.toHaveProperty("company");
    expect(screen.getByRole("button", { name: "Solicitar demo" })).toBeEnabled();
  });

  it("el campo trampa para bots no es accesible", async () => {
    mockApi({});
    renderApp("/login");
    await screen.findByLabelText("Nombre");
    expect(screen.queryByRole("textbox", { name: "Sitio web" })).not.toBeInTheDocument(); // aria-hidden
  });

  it("la landing tiene el botón de modo oscuro", async () => {
    mockApi({});
    renderApp("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Activar modo oscuro" }));
    expect(document.documentElement).toHaveClass("dark");
  });
});
