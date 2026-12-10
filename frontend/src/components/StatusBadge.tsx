import type { MonitorStatus } from "../services/dashboard";

const STYLES: Record<MonitorStatus, string> = {
  ONLINE: "bg-green-100 text-green-800",
  OFFLINE: "bg-red-100 text-red-800",
  WARNING: "bg-amber-100 text-amber-800",
  UNKNOWN: "bg-slate-200 text-slate-700",
};

// El estado se comunica con texto, no solo con color.
export default function StatusBadge({ status }: { status: MonitorStatus }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[status]}`}>{status}</span>;
}
