import { useTheme } from "./context";

/** Colores de Recharts según el tema: los gráficos SVG no heredan las clases de Tailwind. */
export function useChartTheme() {
  const dark = useTheme().theme === "dark";
  return {
    axis: dark ? "#94a3b8" : "#64748b", // slate-400 / slate-500
    grid: dark ? "#1e293b" : "#e2e8f0", // slate-800 / slate-200
    tooltip: {
      contentStyle: {
        backgroundColor: dark ? "#0f172a" : "#ffffff",
        border: `1px solid ${dark ? "#334155" : "#e2e8f0"}`,
        borderRadius: 6,
        color: dark ? "#e2e8f0" : "#0f172a",
      },
      labelStyle: { color: dark ? "#cbd5e1" : "#334155" },
      cursor: { stroke: dark ? "#475569" : "#cbd5e1" },
    },
    availability: { stroke: dark ? "#4ade80" : "#16a34a", fill: dark ? "#14532d" : "#bbf7d0" },
    response: dark ? "#60a5fa" : "#2563eb",
  };
}
