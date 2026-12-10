import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { admin, checksTask, cleanupTask, json, mkRun, mkTask, mockApi, renderApp, summaryTask, taskTypes, viewer } from "../../test/helpers";
import type { AutomationRun, AutomationTask } from "../../services/automations";
import type { Page } from "../../services/monitors";
import type { User } from "../../services/auth";

const tech: User = { id: 5, email: "tec@example.com", full_name: "Tomás Técnico", role: "technician", is_active: true };
const page = (items: AutomationRun[], total = items.length, pageNo = 1, pages = total ? Math.ceil(total / 10) : 0): Page<AutomationRun> => ({ items, total, page: pageNo, page_size: 10, pages });
const TASKS = [checksTask, cleanupTask, summaryTask];

type Handler = (init?: RequestInit, p?: URLSearchParams) => Response;
function setup(opts: { user?: User; tasks?: AutomationTask[]; runs?: (p: URLSearchParams) => Page<AutomationRun>; extra?: Record<string, Handler> } = {}) {
  sessionStorage.setItem("pyops.token", "tok");
  const runCalls: URLSearchParams[] = [];
  const spy = mockApi({
    "GET /auth/me": () => json(opts.user ?? admin),
    "GET /automations": () => json(opts.tasks ?? TASKS),
    "GET /automations/types": () => json(taskTypes),
    "GET /automations/runs": (_, p) => { runCalls.push(p!); return json(opts.runs ? opts.runs(p!) : page([])); },
    ...opts.extra,
  });
  renderApp("/automations");
  return { spy, runCalls };
}
const sent = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) => {
  const c = spy.mock.calls.find(([u, i]) => String(u).endsWith(suffix) && i?.method === method);
  return c ? JSON.parse(String(c[1]?.body ?? "null")) : undefined;
};
const called = (spy: ReturnType<typeof mockApi>, method: string, suffix: string) =>
  spy.mock.calls.some(([u, i]) => String(u).endsWith(suffix) && (i?.method ?? "GET") === method);

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("Automatizaciones — tareas", () => {
  it("muestra nombre, estado, frecuencia, última y próxima ejecución, y el resultado", async () => {
    setup();
    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(3);
    const [checks, cleanup, summary] = cards.map((c) => within(c));
    expect(checks.getByText("Habilitada")).toBeInTheDocument();
    expect(checks.getByText("cada 10 s")).toBeInTheDocument();
    expect(checks.getByText("Ejecutó 2 comprobación(es) de monitores")).toBeInTheDocument();
    expect(cleanup.getByText("Deshabilitada")).toBeInTheDocument();
    expect(cleanup.getByText("Sin ejecuciones")).toBeInTheDocument();
    expect(cleanup.getByText(/Conservar resultados de comprobación \(días\): 90/)).toBeInTheDocument();
    expect(cleanup.getAllByText("—").length).toBeGreaterThan(0); // deshabilitada: sin próxima ejecución
    expect(summary.getByText("cada 1 d")).toBeInTheDocument();
    expect(summary.getByText("OK")).toBeInTheDocument();
    expect(summary.getByText(/Publicar el resumen como alerta informativa: sí/)).toBeInTheDocument();
    expect(screen.getByText(/no es posible ejecutar comandos ni código propio/)).toBeInTheDocument();
  });

  it("muestra «En ejecución» cuando la tarea corre", async () => {
    setup({ tasks: [mkTask({ is_running: true })] });
    expect(await screen.findByText("En ejecución")).toBeInTheDocument();
  });

  it("los permisos de la interfaz siguen al rol: consulta / técnico / administrador", async () => {
    setup({ user: viewer });
    await screen.findAllByRole("article");
    for (const n of [/Ejecutar ahora/, /Deshabilitar/, /Habilitar/, /Editar/, /Eliminar/, /Nueva tarea/]) expect(screen.queryByRole("button", { name: n })).not.toBeInTheDocument();
    vi.restoreAllMocks(); sessionStorage.clear();
  });

  it("el técnico solo puede ejecutar y habilitar/deshabilitar", async () => {
    setup({ user: tech });
    await screen.findAllByRole("article");
    expect(screen.getByRole("button", { name: "Ejecutar ahora Limpieza de registros antiguos" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Habilitar Limpieza de registros antiguos" })).toBeInTheDocument();
    for (const n of [/Editar/, /Eliminar/, /Nueva tarea/]) expect(screen.queryByRole("button", { name: n })).not.toBeInTheDocument();
  });

  it("el administrador ve todo, pero no puede eliminar la tarea del sistema", async () => {
    setup();
    await screen.findAllByRole("article");
    expect(screen.getByRole("button", { name: /Nueva tarea/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar Comprobación programada de monitores" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Eliminar Comprobación programada de monitores" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Eliminar Limpieza de registros antiguos" })).toBeInTheDocument();
  });

  it("ejecutar ahora muestra el resultado y los rechazos del backend", async () => {
    const { spy } = setup({ extra: { "POST /automations/3/run": () => json({ task: summaryTask, run: mkRun({ trigger: "manual", message: "Resumen listo" }) }), "POST /automations/2/run": () => json({ detail: "Demasiadas ejecuciones manuales. Espera un minuto" }, 429) } });
    await userEvent.click(await screen.findByRole("button", { name: "Ejecutar ahora Resumen diario de disponibilidad" }));
    expect(await screen.findByText("Resumen diario de disponibilidad: OK — Resumen listo")).toBeInTheDocument();
    expect(called(spy, "POST", "/automations/3/run")).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Ejecutar ahora Limpieza de registros antiguos" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Demasiadas ejecuciones manuales");
  });

  it("habilitar/deshabilitar sin riesgo no pide confirmación", async () => {
    const { spy } = setup({ extra: { "PATCH /automations/3": () => json({ ...summaryTask, is_enabled: false }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Deshabilitar Resumen diario de disponibilidad" }));
    await vi.waitFor(() => expect(sent(spy, "PATCH", "/automations/3")).toEqual({ is_enabled: false }));
  });

  it("deshabilitar el monitoreo exige confirmar y advierte que se detiene todo", async () => {
    const { spy } = setup({ extra: { "PATCH /automations/1": () => json({ ...checksTask, is_enabled: false }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Deshabilitar Comprobación programada de monitores" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("se detiene TODO el monitoreo automático");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(called(spy, "PATCH", "/automations/1")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Deshabilitar Comprobación programada de monitores" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Deshabilitar" }));
    await vi.waitFor(() => expect(sent(spy, "PATCH", "/automations/1")).toEqual({ is_enabled: false }));
  });

  it("habilitar la limpieza (borra datos) exige confirmar", async () => {
    const { spy } = setup({ extra: { "PATCH /automations/2": () => json({ ...cleanupTask, is_enabled: true }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Habilitar Limpieza de registros antiguos" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("se eliminarán automáticamente");
    expect(dialog).toHaveTextContent("Las alertas sin leer y la auditoría nunca se borran");
    expect(called(spy, "PATCH", "/automations/2")).toBe(false);
    await userEvent.click(within(dialog).getByRole("button", { name: "Habilitar" }));
    await vi.waitFor(() => expect(sent(spy, "PATCH", "/automations/2")).toEqual({ is_enabled: true }));
  });

  it("elimina una tarea con confirmación (el historial se conserva)", async () => {
    const { spy } = setup({ extra: { "DELETE /automations/2": () => new Response(null, { status: 204 }) } });
    await userEvent.click(await screen.findByRole("button", { name: "Eliminar Limpieza de registros antiguos" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Su historial de ejecuciones se conserva");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(called(spy, "DELETE", "/automations/2")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Eliminar Limpieza de registros antiguos" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Eliminar" }));
    await vi.waitFor(() => expect(called(spy, "DELETE", "/automations/2")).toBe(true));
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("error de carga con reintento y estado vacío", async () => {
    let n = 0;
    setup({ extra: { "GET /automations": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json([summaryTask])) } });
    expect(await screen.findByText(/No se pudieron cargar las tareas: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findAllByRole("article")).toHaveLength(1);
  });
});

describe("Automatizaciones — crear y editar", () => {
  async function openCreate() {
    await userEvent.click(await screen.findByRole("button", { name: /Nueva tarea/ }));
    return within(screen.getByRole("dialog"));
  }

  it("el selector ofrece solo tipos del catálogo (sin la tarea del sistema) y rellena los valores por defecto", async () => {
    setup();
    const d = await openCreate();
    const select = await d.findByLabelText("Tipo de tarea");
    const options = within(select).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["Selecciona…", "Limpieza de registros antiguos", "Resumen de disponibilidad"]);
    expect(d.getByText(/No es posible ejecutar comandos ni código propio/)).toBeInTheDocument();
    await userEvent.selectOptions(select, "cleanup_old_results");
    expect(d.getByLabelText("Cada")).toHaveValue("1");
    expect(d.getByLabelText("Unidad")).toHaveValue("d");
    expect(d.getByLabelText("Conservar resultados de comprobación (días)")).toHaveValue("90");
    expect(d.getByLabelText("Conservar eventos y alertas leídas (días)")).toHaveValue("365");
    await userEvent.selectOptions(select, "availability_summary");
    expect(d.getByLabelText("Ventana de análisis (horas)")).toHaveValue("24");
    expect(d.getByLabelText("Publicar el resumen como alerta informativa")).toBeChecked();
  });

  it("valida nombre, frecuencia y configuración sin llamar a la API", async () => {
    const { spy } = setup();
    const d = await openCreate();
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(d.getByText("Elige el tipo de tarea")).toBeInTheDocument();
    await userEvent.selectOptions(await d.findByLabelText("Tipo de tarea"), "cleanup_old_results");
    await userEvent.clear(d.getByLabelText("Cada"));
    await userEvent.type(d.getByLabelText("Cada"), "10");
    await userEvent.selectOptions(d.getByLabelText("Unidad"), "min");
    fireEvent.change(d.getByLabelText("Conservar resultados de comprobación (días)"), { target: { value: "5" } });
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(d.getByText("Ingresa un nombre")).toBeInTheDocument();
    expect(d.getByText("Debe estar entre 1 h y 30 d")).toBeInTheDocument();
    expect(d.getByText("Debe ser un entero entre 7 y 3650")).toBeInTheDocument();
    expect(called(spy, "POST", "/automations")).toBe(false);
  });

  it("crea una tarea con la configuración del catálogo y refresca la lista", async () => {
    const created = mkTask({ id: 9, name: "Limpieza semanal", task_type: "cleanup_old_results", task_type_label: "Limpieza de registros antiguos" });
    const tasks = [...TASKS];
    const { spy } = setup({ tasks, extra: { "POST /automations": () => { tasks.push(created); return json(created, 201); } } });
    const d = await openCreate();
    await userEvent.selectOptions(await d.findByLabelText("Tipo de tarea"), "cleanup_old_results");
    await userEvent.type(d.getByLabelText("Nombre"), "Limpieza semanal");
    await userEvent.clear(d.getByLabelText("Cada"));
    await userEvent.type(d.getByLabelText("Cada"), "7");
    fireEvent.change(d.getByLabelText("Conservar resultados de comprobación (días)"), { target: { value: "30" } });
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("heading", { name: /Limpieza semanal/ })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sent(spy, "POST", "/automations")).toEqual({
      name: "Limpieza semanal", description: null, task_type: "cleanup_old_results", frequency_seconds: 604800, is_enabled: true,
      config: { check_results_days: 30, events_days: 365, runs_days: 90 },
    });
  });

  it("muestra el rechazo del backend y mantiene el formulario", async () => {
    setup({ extra: { "POST /automations": () => json({ detail: "Ya existe una tarea con ese nombre" }, 409) } });
    const d = await openCreate();
    await userEvent.selectOptions(await d.findByLabelText("Tipo de tarea"), "availability_summary");
    await userEvent.type(d.getByLabelText("Nombre"), "Resumen diario de disponibilidad");
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ya existe una tarea con ese nombre");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("edita con los datos precargados (frecuencia en la unidad más natural)", async () => {
    const { spy } = setup({ extra: { "PATCH /automations/2": () => json(cleanupTask) } });
    await userEvent.click(await screen.findByRole("button", { name: "Editar Limpieza de registros antiguos" }));
    const d = within(screen.getByRole("dialog"));
    expect(await d.findByLabelText("Nombre")).toHaveValue("Limpieza de registros antiguos");
    expect(d.getByLabelText("Cada")).toHaveValue("1");
    expect(d.getByLabelText("Unidad")).toHaveValue("d");
    expect(d.queryByLabelText("Tipo de tarea")).not.toBeInTheDocument();
    expect(d.queryByLabelText(/Habilitar al crear/)).not.toBeInTheDocument();
    fireEvent.change(d.getByLabelText("Conservar eventos y alertas leídas (días)"), { target: { value: "120" } });
    await userEvent.click(d.getByRole("button", { name: "Guardar" }));
    await vi.waitFor(() => expect(sent(spy, "PATCH", "/automations/2")).toEqual({
      name: "Limpieza de registros antiguos", description: null, frequency_seconds: 86400,
      config: { check_results_days: 90, events_days: 120, runs_days: 90 },
    }));
  });

  it("la tarea del sistema no tiene opciones de configuración, solo frecuencia", async () => {
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "Editar Comprobación programada de monitores" }));
    const d = within(screen.getByRole("dialog"));
    expect(await d.findByLabelText("Cada")).toHaveValue("10");
    expect(d.getByLabelText("Unidad")).toHaveValue("s");
    expect(d.queryByLabelText(/días|horas/)).not.toBeInTheDocument();
  });
});

describe("Automatizaciones — historial de ejecuciones", () => {
  const runs = [
    mkRun({ id: 3, trigger: "manual", triggered_by: 1, triggered_by_name: "Ana Admin", details: { overall_percent: 99.5 } }),
    mkRun({ id: 2, trigger: "schedule", status: "ERROR", message: "Error interno al ejecutar la tarea" }),
    mkRun({ id: 1, task_id: null, task_name: "Tarea antigua", status: "WARNING", message: "parcial" }),
  ];

  it("muestra origen, usuario (o Sistema), resultado, duración y detalle desplegable", async () => {
    setup({ runs: () => page(runs) });
    const table = within(await screen.findByRole("table"));
    const rows = table.getAllByRole("row").slice(1).map((r) => within(r));
    expect(rows[0].getByText("Manual")).toBeInTheDocument();
    expect(rows[0].getByText("Ana Admin")).toBeInTheDocument();
    expect(rows[1].getByText("Programada")).toBeInTheDocument();
    expect(rows[1].getByText("Sistema")).toBeInTheDocument();
    expect(rows[1].getByText("ERROR")).toBeInTheDocument();
    expect(rows[2].getByText("(eliminada)")).toBeInTheDocument();
    expect(rows[2].getByText("WARNING")).toBeInTheDocument();
    expect(rows[0].getByText("120 ms")).toBeInTheDocument();
    expect(rows[1].queryByText("Ver detalle")).not.toBeInTheDocument();
    expect(table.getByText(/"overall_percent": 99.5/)).toBeInTheDocument();
  });

  it("los filtros se envían a la API", async () => {
    const { runCalls } = setup({ runs: () => page(runs) });
    await screen.findByRole("table");
    await userEvent.selectOptions(screen.getByLabelText("Tarea"), "3");
    await vi.waitFor(() => expect(runCalls.at(-1)!.get("task_id")).toBe("3"));
    await userEvent.selectOptions(screen.getByLabelText("Resultado"), "ERROR");
    await vi.waitFor(() => expect(runCalls.at(-1)!.get("status")).toBe("ERROR"));
    await userEvent.selectOptions(screen.getByLabelText("Origen"), "manual");
    await vi.waitFor(() => expect(runCalls.at(-1)!.get("trigger")).toBe("manual"));
    expect(runCalls.at(-1)!.get("page")).toBe("1");
  });

  it("pagina, y explica el estado vacío", async () => {
    const ten = Array.from({ length: 10 }, (_, i) => mkRun({ id: 100 + i, task_name: `Tarea ${i}` }));
    const { runCalls } = setup({ runs: (p) => (p.get("page") === "2" ? page([mkRun({ id: 300, task_name: "Última tarea" })], 11, 2, 2) : page(ten, 11, 1, 2)) });
    expect(await screen.findByText("Mostrando 1–10 de 11")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(await screen.findByText("Última tarea")).toBeInTheDocument();
    expect(runCalls.at(-1)!.get("page")).toBe("2");
  });

  it("sin ejecuciones muestra un estado vacío", async () => {
    setup({ runs: () => page([]) });
    expect(await screen.findByText("Aún no hay ejecuciones registradas")).toBeInTheDocument();
  });

  it("error de carga con reintento", async () => {
    let n = 0;
    setup({ extra: { "GET /automations/runs": () => (++n === 1 ? json({ detail: "Error interno" }, 500) : json(page(runs))) } });
    expect(await screen.findByText(/No se pudo cargar el historial de ejecuciones: Error interno/)).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Reintentar" })[0]);
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });
});
