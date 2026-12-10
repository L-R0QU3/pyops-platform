import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import EmptyState from "../../components/EmptyState";
import { formatHour } from "../../utils/format";
import type { DashboardSummary } from "../../services/dashboard";

export default function AvailabilityChart({ series }: { series: DashboardSummary["availability_series"] }) {
  if (!series.some((p) => p.checks > 0)) {
    return <EmptyState title="Aún no hay comprobaciones en las últimas 24 horas" hint="El gráfico aparecerá cuando los monitores empiecen a ejecutarse." />;
  }
  const data = series.map((p) => ({ label: formatHour(p.hour), value: p.availability_percent }));
  return (
    <div className="h-64" aria-label="Gráfico de disponibilidad por hora">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="label" fontSize={12} interval={3} />
          <YAxis domain={[0, 100]} fontSize={12} unit="%" />
          <Tooltip formatter={(v) => (v === null || v === undefined ? "Sin datos" : `${v} %`)} />
          <Area type="monotone" dataKey="value" name="Disponibilidad" stroke="#16a34a" fill="#bbf7d0" connectNulls={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
