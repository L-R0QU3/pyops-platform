import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import EmptyState from "../../components/EmptyState";
import { formatHour } from "../../utils/format";
import type { DashboardSummary } from "../../services/dashboard";
import { useChartTheme } from "../theme/useChartTheme";

export default function AvailabilityChart({ series }: { series: DashboardSummary["availability_series"] }) {
  const c = useChartTheme();
  if (!series.some((p) => p.checks > 0)) {
    return <EmptyState title="Aún no hay comprobaciones en las últimas 24 horas" hint="El gráfico aparecerá cuando los monitores empiecen a ejecutarse." />;
  }
  const data = series.map((p) => ({ label: formatHour(p.hour), value: p.availability_percent }));
  return (
    <div className="h-64" aria-label="Gráfico de disponibilidad por hora">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={c.grid} />
          <XAxis dataKey="label" fontSize={12} interval={3} tick={{ fill: c.axis }} stroke={c.grid} />
          <YAxis domain={[0, 100]} fontSize={12} unit="%" tick={{ fill: c.axis }} stroke={c.grid} />
          <Tooltip
            formatter={(v) => (v === null || v === undefined ? "Sin datos" : `${v} %`)}
            contentStyle={c.tooltip.contentStyle}
            labelStyle={c.tooltip.labelStyle}
            cursor={c.tooltip.cursor}
          />
          <Area type="monotone" dataKey="value" name="Disponibilidad" stroke={c.availability.stroke} fill={c.availability.fill} connectNulls={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
