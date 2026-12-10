import type { Theme } from "./context";

export const THEME_KEY = "pyops.theme";

function readStored(): Theme | null {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "dark" || v === "light" ? v : null;
  } catch {
    return null; // modo privado o almacenamiento bloqueado
  }
}

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

/** Tema inicial: lo que eligió el usuario; si nunca eligió, el del sistema operativo. */
export function initialTheme(): Theme {
  return readStored() ?? (systemPrefersDark() ? "dark" : "light");
}

export function storeTheme(theme: Theme): void {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    /* sin almacenamiento: el tema vale para esta visita */
  }
}
