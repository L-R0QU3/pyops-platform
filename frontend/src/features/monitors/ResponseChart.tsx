import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import EmptyState from "../../components/EmptyState";
import type { CheckResult } from "../../services/monitors";
import { formatDateTime } from "../../utils/format";

export default function ResponseChart({ results }: { results: CheckResult[] }) {
  const points = results
    .filter((r) => r.response_time_ms !== null)
    .map((r) => ({ label: formatDateTime(r.checked_at), ms: Math.round(r.response_time_ms as number) }))
    .reverse(); // la API devuelve lo más reciente primero
  if (points.length === 0) return <EmptyState title="Aún no hay tiempos de respuesta registrados" />;
  return (
    <div className="h-56" aria-label="Gráfico de tiempo de respuesta">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="label" hide />
          <YAxis fontSize={12} unit=" ms" />
          <Tooltip />
          <Line type="monotone" dataKey="ms" name="Respuesta" stroke="#2563eb" dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
