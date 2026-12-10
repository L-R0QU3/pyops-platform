import { Moon, Sun } from "lucide-react";
import { useTheme } from "./context";

/** Botón sol/luna. Muestra el icono del tema al que se cambiará. */
export default function ThemeToggle({ className = "" }: { className?: string }) {
  const { theme, toggleTheme } = useTheme();
  const toDark = theme === "light";
  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={toDark ? "Activar modo oscuro" : "Activar modo claro"}
      title={toDark ? "Modo oscuro" : "Modo claro"}
      className={`rounded p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 ${className}`}
    >
      {toDark ? <Moon size={18} /> : <Sun size={18} />}
    </button>
  );
}
