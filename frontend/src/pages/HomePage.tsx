import { useQuery } from "@tanstack/react-query";
import { getHealth } from "../services/api";

export default function HomePage() {
  const { data, isPending, error } = useQuery({ queryKey: ["health"], queryFn: getHealth });

  return (
    <section>
      <h2 className="mb-4 text-2xl font-semibold">Estado del sistema</h2>
      {isPending && <p>Comprobando API…</p>}
      {error && <p role="alert" className="text-red-600 dark:text-red-400">No se pudo contactar la API: {error.message}</p>}
      {data && (
        <p className="text-green-700 dark:text-green-400">
          API: {data.status} · Base de datos: {data.database} · Entorno: {data.environment}
        </p>
      )}
      <p className="mt-6 text-sm text-slate-500 dark:text-slate-400">
        El dashboard con métricas reales se implementa en la FASE 2 (requiere autenticación).
      </p>
    </section>
  );
}
