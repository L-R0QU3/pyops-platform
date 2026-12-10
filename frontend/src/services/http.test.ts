import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  vi.resetModules();
});

async function urlCalledWith(env: string | undefined): Promise<string> {
  vi.restoreAllMocks();
  if (env !== undefined) vi.stubEnv("VITE_API_URL", env);
  vi.resetModules();
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 200 }));
  const { apiFetch } = await import("./http");
  await apiFetch("/health");
  return String(spy.mock.calls[0][0]);
}

describe("URL de la API", () => {
  it("sin VITE_API_URL usa rutas relativas (proxy de Vite en desarrollo/Docker)", async () => {
    expect(await urlCalledWith("")).toBe("/api/v1/health");
  });

  it("en producción usa VITE_API_URL y tolera la barra final", async () => {
    expect(await urlCalledWith("https://pyops-api.onrender.com/")).toBe("https://pyops-api.onrender.com/api/v1/health");
    expect(await urlCalledWith(" https://api.example.com ")).toBe("https://api.example.com/api/v1/health");
  });
});
