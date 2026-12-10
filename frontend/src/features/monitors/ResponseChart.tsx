import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import EmptyState from "../../components/EmptyState";
import type { CheckResult } from "../../services/monitors";
import { formatDateTime } from "../../utils/format";
import { useChartTheme } from "../theme/useChartTheme";

export default function ResponseChart({ results }: { results: CheckResult[] }) {
  const c = useChartTheme();
  const points = results
    .filter((r) => r.response_time_ms !== null)
    .map((r) => ({ label: formatDateTime(r.checked_at), ms: Math.round(r.response_time_ms as number) }))
    .reverse(); // la API devuelve lo más reciente primero
  if (points.length === 0) return <EmptyState title="Aún no hay tiempos de respuesta registrados" />;
  return (
    <div className="h-56" aria-label="Gráfico de tiempo de respuesta">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={c.grid} />
          <XAxis dataKey="label" hide />
          <YAxis fontSize={12} unit=" ms" tick={{ fill: c.axis }} stroke={c.grid} />
          <Tooltip contentStyle={c.tooltip.contentStyle} labelStyle={c.tooltip.labelStyle} cursor={c.tooltip.cursor} />
          <Line type="monotone" dataKey="ms" name="Respuesta" stroke={c.response} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
