import type { Severity } from "../services/incidents";

const STYLES: Record<Severity, string> = {
  INFO: "bg-blue-100 text-blue-800",
  WARNING: "bg-amber-100 text-amber-800",
  CRITICAL: "bg-red-100 text-red-800",
};

// La severidad se comunica con texto, no solo con color.
export default function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[severity]}`}>{severity}</span>;
}
