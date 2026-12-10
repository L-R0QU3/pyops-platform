import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "./ThemeContext";
import ThemeToggle from "./ThemeToggle";
import { THEME_KEY } from "./storage";
import { useTheme } from "./context";
import { useChartTheme } from "./useChartTheme";

const wrapper = ({ children }: { children: ReactNode }) => <ThemeProvider>{children}</ThemeProvider>;

afterEach(() => {
  localStorage.clear();
  document.documentElement.classList.remove("dark");
  document.documentElement.style.colorScheme = "";
  vi.unstubAllGlobals();
});

describe("Modo oscuro", () => {
  it("el botón alterna el tema, la clase de <html> y lo guarda en localStorage", async () => {
    render(<ThemeProvider><ThemeToggle /></ThemeProvider>);
    const btn = screen.getByRole("button", { name: "Activar modo oscuro" });
    expect(document.documentElement).not.toHaveClass("dark");
    await userEvent.click(btn);
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement.style.colorScheme).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    await userEvent.click(screen.getByRole("button", { name: "Activar modo claro" }));
    expect(document.documentElement).not.toHaveClass("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("al recargar respeta lo que se guardó", () => {
    localStorage.setItem(THEME_KEY, "dark");
    const { result } = renderHook(() => useTheme(), { wrapper });
    expect(result.current.theme).toBe("dark");
    expect(document.documentElement).toHaveClass("dark");
  });

  it("sin preferencia guardada sigue al sistema operativo", () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("dark"), media: q, addEventListener() {}, removeEventListener() {} }));
    const { result } = renderHook(() => useTheme(), { wrapper });
    expect(result.current.theme).toBe("dark");
  });

  it("un valor guardado inválido se ignora", () => {
    localStorage.setItem(THEME_KEY, "morado");
    const { result } = renderHook(() => useTheme(), { wrapper });
    expect(result.current.theme).toBe("light");
  });

  it("si localStorage falla, el tema funciona igual durante la visita", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("bloqueado"); });
    const { result } = renderHook(() => useTheme(), { wrapper });
    act(() => result.current.toggleTheme());
    expect(result.current.theme).toBe("dark");
    vi.restoreAllMocks();
  });

  it("los gráficos usan colores de ejes y tooltip según el tema", () => {
    const { result } = renderHook(() => ({ chart: useChartTheme(), theme: useTheme() }), { wrapper });
    const light = result.current.chart;
    act(() => result.current.theme.setTheme("dark"));
    const dark = result.current.chart;
    expect(dark.axis).not.toBe(light.axis);
    expect(dark.tooltip.contentStyle.backgroundColor).toBe("#0f172a");
    expect(light.tooltip.contentStyle.backgroundColor).toBe("#ffffff");
  });
});
