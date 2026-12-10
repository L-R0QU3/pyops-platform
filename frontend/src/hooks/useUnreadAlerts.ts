import { useQuery } from "@tanstack/react-query";
import { getUnreadCount } from "../services/incidents";

/** Notificaciones internas: número de alertas sin leer (se refresca solo). */
export function useUnreadAlerts(): number {
  const { data } = useQuery({ queryKey: ["alerts-unread"], queryFn: getUnreadCount, refetchInterval: 30_000 });
  return data?.unread ?? 0;
}
