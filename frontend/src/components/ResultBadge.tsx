import type { RunStatus } from "../services/automations";

const STYLES: Record<RunStatus, string> = {
  OK: "bg-green-100 text-green-800",
  WARNING: "bg-amber-100 text-amber-800",
  ERROR: "bg-red-100 text-red-800",
};

// El resultado se comunica con texto, no solo con color.
export default function ResultBadge({ status }: { status: RunStatus }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[status]}`}>{status}</span>;
}
