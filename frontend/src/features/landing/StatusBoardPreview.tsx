/**
 * Ilustración del producto: el tablero de disponibilidad, lo más reconocible de una herramienta de monitoreo.
 * Datos ficticios y deterministas (la misma imagen en cada carga). El estado va en texto, no solo en color.
 */
type Tick = "up" | "slow" | "down";
type Row = { name: string; target: string; status: "up" | "slow" | "down"; reading: string; pattern: (i: number) => Tick };

const BARS = 40;
const ROWS: Row[] = [
  { name: "Sitio web", target: "www.empresa.cl", status: "up", reading: "142 ms", pattern: () => "up" },
  { name: "API de pagos", target: "api.empresa.cl/health", status: "up", reading: "318 ms",
    pattern: (i) => (i >= 17 && i <= 19 ? "slow" : "up") },
  { name: "Portal de clientes", target: "portal.empresa.cl", status: "down", reading: "Caído",
    pattern: (i) => (i >= BARS - 4 ? "down" : i === 9 ? "down" : "up") },
  { name: "VPN oficina", target: "vpn.empresa.cl:443", status: "slow", reading: "1,9 s",
    pattern: (i) => (i >= BARS - 7 || i === 25 ? "slow" : "up") },
  { name: "Correo saliente", target: "mail.empresa.cl:587", status: "up", reading: "41 ms", pattern: () => "up" },
];

const TICK: Record<Tick, string> = { up: "bg-emerald-500", slow: "bg-amber-400", down: "bg-red-500" };
const READING: Record<Row["status"], string> = { up: "text-slate-300", slow: "text-amber-300", down: "text-red-400" };
const LABEL: Record<Row["status"], string> = { up: "en línea", slow: "lento", down: "fuera de servicio" };

export default function StatusBoardPreview() {
  return (
    <figure
      role="img"
      aria-label="Vista previa del tablero de PyOps: cinco servicios; el portal de clientes está caído y la VPN responde lento."
      className="relative overflow-hidden rounded-xl border border-slate-800 bg-ink text-slate-200 shadow-[0_30px_60px_-20px_rgba(11,18,32,0.55)] dark:border-slate-700 dark:bg-slate-900"
    >
      <div className="flex items-baseline justify-between border-b border-slate-800 px-5 py-3.5">
        <p className="font-medium text-white">Estado de los servicios</p>
        <p className="text-xs text-slate-400">Últimas 24 horas</p>
      </div>

      <ul className="divide-y divide-slate-800/80">
        {ROWS.map((row, r) => (
          <li key={row.name} className="grid grid-cols-[minmax(0,9rem)_1fr_4.5rem] items-center gap-4 px-5 py-3 max-sm:grid-cols-[1fr_4.5rem]">
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-white">{row.name}</p>
              <p className="truncate font-mono text-[11px] text-slate-500">{row.target}</p>
            </div>
            <div className="flex h-7 items-end gap-[3px] max-sm:col-span-2 max-sm:row-start-2" aria-hidden="true">
              {Array.from({ length: BARS }, (_, i) => {
                const t = row.pattern(i);
                return (
                  <span
                    key={i}
                    className={`landing-tick h-full flex-1 rounded-[2px] ${TICK[t]} ${t === "up" ? "opacity-80" : ""}`}
                    style={{ animationDelay: `${r * 90 + i * 14}ms` }}
                  />
                );
              })}
            </div>
            <p className={`text-right font-mono text-sm tabular-nums ${READING[row.status]}`}>
              {row.reading}
              <span className="sr-only"> ({LABEL[row.status]})</span>
            </p>
          </li>
        ))}
      </ul>

      <div className="m-4 mt-2 flex items-start gap-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3">
        <span className="mt-0.5 rounded bg-red-500 px-1.5 py-0.5 text-[11px] font-semibold text-white">CRITICAL</span>
        <div className="min-w-0 text-sm">
          <p className="font-medium text-white">Portal de clientes está fuera de servicio</p>
          <p className="text-slate-400">El servidor respondió HTTP 500. Hace 12 minutos.</p>
        </div>
      </div>
      <figcaption className="sr-only">Ilustración con datos de ejemplo</figcaption>
    </figure>
  );
}
