import { useQuery } from "@tanstack/react-query";
import { listMonitors } from "../services/monitors";

/** Monitores para los desplegables de filtro (hasta 100, ordenados por nombre en el backend). */
export function useMonitorOptions() {
  const { data } = useQuery({ queryKey: ["monitors-options"], queryFn: () => listMonitors({ page: 1, page_size: 100 }), staleTime: 60_000 });
  return data?.items ?? [];
}
