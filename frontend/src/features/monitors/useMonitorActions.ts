import { useMutation, useQueryClient } from "@tanstack/react-query";
import { archiveMonitor, checkNow, restoreMonitor, updateMonitor, type Monitor } from "../../services/monitors";

/** Acciones sobre un monitor con la invalidación de cachés que todas necesitan. */
export function useMonitorActions(onDone?: () => void) {
  const qc = useQueryClient();
  const refresh = async (id: number) => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["monitors"] }),
      qc.invalidateQueries({ queryKey: ["monitor", id] }),
      qc.invalidateQueries({ queryKey: ["monitor-history", id] }),
      qc.invalidateQueries({ queryKey: ["monitor-stats", id] }),
      qc.invalidateQueries({ queryKey: ["monitor-chart", id] }),
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] }),
      qc.invalidateQueries({ queryKey: ["events"] }),
      qc.invalidateQueries({ queryKey: ["alerts"] }),
      qc.invalidateQueries({ queryKey: ["alerts-unread"] }),
      qc.invalidateQueries({ queryKey: ["history"] }),
    ]);
  };
  const check = useMutation({ mutationFn: (id: number) => checkNow(id), onSuccess: (_, id) => refresh(id) });
  const toggle = useMutation({
    mutationFn: (m: Monitor) => updateMonitor(m.id, { is_enabled: !m.is_enabled }),
    onSuccess: (_, m) => refresh(m.id),
  });
  const archive = useMutation({
    mutationFn: (id: number) => archiveMonitor(id),
    onSuccess: (_, id) => refresh(id),
    onSettled: () => onDone?.(),
  });
  const restore = useMutation({ mutationFn: (id: number) => restoreMonitor(id), onSuccess: (_, id) => refresh(id) });
  const error = check.error ?? toggle.error ?? archive.error ?? restore.error;
  return { check, toggle, archive, restore, error };
}
