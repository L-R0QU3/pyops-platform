import { useCallback, useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Activity, BellRing, Boxes, CalendarClock, ShieldCheck, Users } from "lucide-react";
import { useAuth } from "../features/auth/context";
import LoginDialog from "../features/landing/LoginDialog";
import StatusBoardPreview from "../features/landing/StatusBoardPreview";
import ThemeToggle from "../features/theme/ThemeToggle";
import { sendDemoRequest } from "../services/demoRequests";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function safeRedirect(from: unknown): string {
  // Solo rutas internas (evita redirecciones abiertas).
  return typeof from === "string" && from.startsWith("/") && !from.startsWith("//") && from !== "/login" ? from : "/";
}

function Logo() {
  return (
    <span className="flex items-center gap-2 text-lg font-semibold tracking-tight">
      <svg viewBox="0 0 32 32" className="h-7 w-7" aria-hidden="true">
        <rect width="32" height="32" rx="7" className="fill-cobalt-500" />
        <path d="M5 17h5l3-7 5 13 3-6h6" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      PyOps
    </span>
  );
}

const FEATURES = [
  { icon: Activity, title: "Monitoreo HTTP y TCP", text: "Comprueba sitios, APIs y puertos cada minuto y distingue entre caído, lento y sin datos." },
  { icon: BellRing, title: "Alertas sin ruido", text: "Avisa cuando un servicio cambia de estado, no en cada comprobación. Una caída es una alerta." },
  { icon: Boxes, title: "Inventario de equipos", text: "Routers, servidores y PCs con su IP, garantía y responsable, vinculados a lo que monitoreas." },
  { icon: CalendarClock, title: "Automatizaciones seguras", text: "Resúmenes de disponibilidad y limpieza de registros programados. Sin scripts arbitrarios." },
  { icon: ShieldCheck, title: "Auditoría de cada cambio", text: "Quién cambió qué y cuándo, sin guardar nunca contraseñas ni tokens." },
  { icon: Users, title: "Acceso por roles", text: "Administradores, técnicos y usuarios de consulta: cada uno ve y hace solo lo que le corresponde." },
];

function DemoRequestForm() {
  const [values, setValues] = useState({ name: "", email: "", company: "", message: "", website: "" });
  const [errors, setErrors] = useState<Partial<Record<"name" | "email" | "message", string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const set = (k: keyof typeof values) => (e: { target: { value: string } }) => setValues((v) => ({ ...v, [k]: e.target.value }));

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const next: typeof errors = {};
    if (values.name.trim().length < 2) next.name = "Ingresa tu nombre";
    if (!EMAIL_RE.test(values.email.trim())) next.email = "Ingresa un correo válido";
    if (values.message.trim().length < 10) next.message = "Cuéntanos un poco más (mínimo 10 caracteres)";
    setErrors(next);
    setFormError(null);
    if (Object.keys(next).length > 0) return;
    setSubmitting(true);
    try {
      const res = await sendDemoRequest({
        name: values.name.trim(),
        email: values.email.trim(),
        company: values.company.trim() || undefined,
        message: values.message.trim(),
        website: values.website || undefined,
      });
      setSent(res.message);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "No se pudo enviar la solicitud");
    } finally {
      setSubmitting(false);
    }
  }

  const field =
    "w-full rounded-md border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950";

  if (sent) {
    return (
      <div role="status" className="rounded-xl border border-emerald-600/30 bg-emerald-50 p-7 dark:border-emerald-400/30 dark:bg-emerald-950/30">
        <p className="text-lg font-semibold text-emerald-900 dark:text-emerald-200">Solicitud enviada</p>
        <p className="mt-2 text-emerald-900/80 dark:text-emerald-200/80">{sent}</p>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate aria-labelledby="demo-form-title"
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 sm:p-7 dark:border-slate-800 dark:bg-slate-900">
      <h3 id="demo-form-title" className="sr-only">Formulario para solicitar una demo</h3>
      {formError && (
        <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">{formError}</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="d-name" className="mb-1 block text-sm font-medium">Nombre</label>
          <input id="d-name" autoComplete="name" maxLength={120} value={values.name} onChange={set("name")}
            aria-invalid={!!errors.name} className={field} />
          {errors.name && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.name}</p>}
        </div>
        <div>
          <label htmlFor="d-email" className="mb-1 block text-sm font-medium">Email corporativo</label>
          <input id="d-email" type="email" autoComplete="email" maxLength={254} value={values.email} onChange={set("email")}
            aria-invalid={!!errors.email} className={field} />
          {errors.email && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.email}</p>}
        </div>
      </div>
      <div>
        <label htmlFor="d-company" className="mb-1 block text-sm font-medium">
          Empresa <span className="font-normal text-slate-500 dark:text-slate-400">(opcional)</span>
        </label>
        <input id="d-company" autoComplete="organization" maxLength={150} value={values.company} onChange={set("company")} className={field} />
      </div>
      <div>
        <label htmlFor="d-message" className="mb-1 block text-sm font-medium">Mensaje</label>
        <textarea id="d-message" rows={4} maxLength={2000} value={values.message} onChange={set("message")}
          placeholder="Ej.: 30 sitios web, 2 sucursales y 4 personas en TI"
          aria-invalid={!!errors.message} className={field} />
        {errors.message && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.message}</p>}
      </div>
      {/* Trampa para bots: oculta para personas y lectores de pantalla. */}
      <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label htmlFor="d-website">Sitio web</label>
        <input id="d-website" tabIndex={-1} autoComplete="off" value={values.website} onChange={set("website")} />
      </div>
      <button type="submit" disabled={submitting}
        className="w-full rounded-md bg-cobalt-500 px-4 py-2.5 font-medium text-white hover:bg-cobalt-600 disabled:opacity-60 sm:w-auto">
        {submitting ? "Enviando…" : "Solicitar demo"}
      </button>
    </form>
  );
}

export default function LandingPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const target = safeRedirect(from);
  // Si llegó desde una página protegida (sesión caducada o enlace directo), el login se abre solo.
  const [loginOpen, setLoginOpen] = useState(Boolean(from));
  const closeLogin = useCallback(() => setLoginOpen(false), []);
  const onLoggedIn = useCallback(() => navigate(target, { replace: true }), [navigate, target]);

  if (user) return <Navigate to={target} replace />;

  const secondary =
    "rounded-md border border-slate-300 px-4 py-2.5 font-medium hover:bg-white dark:border-slate-700 dark:hover:bg-slate-900";
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-ink dark:text-slate-100">
      <header className="mx-auto flex max-w-6xl items-center gap-4 px-5 py-5 sm:px-8">
        <Logo />
        <nav aria-label="Secciones" className="ml-6 hidden gap-6 text-sm text-slate-600 md:flex dark:text-slate-400">
          <a href="#funciones" className="hover:text-slate-900 dark:hover:text-white">Qué hace</a>
          <a href="#demo" className="hover:text-slate-900 dark:hover:text-white">Solicitar demo</a>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <button type="button" onClick={() => setLoginOpen(true)}
            className="rounded-md border border-slate-300 px-3.5 py-1.5 text-sm font-medium hover:bg-white dark:border-slate-700 dark:hover:bg-slate-900">
            Iniciar sesión
          </button>
        </div>
      </header>

      <main>
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pb-20 pt-10 sm:px-8 lg:grid-cols-[1fr_1.1fr] lg:gap-14 lg:pt-16">
          <div className="max-w-xl">
            <h1 className="text-balance text-[2.6rem] font-semibold leading-[1.04] tracking-[-0.03em] sm:text-6xl">
              Sabe qué se cayó antes de que te llamen.
            </h1>
            <p className="mt-6 max-w-[34rem] text-lg leading-relaxed text-slate-600 dark:text-slate-400">
              PyOps es monitoreo inteligente para equipos de TI: revisa tus sitios y servicios cada minuto,
              te avisa cuando algo falla y guarda la ficha de cada equipo de la empresa.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <a href="#demo" className="rounded-md bg-cobalt-500 px-4 py-2.5 font-medium text-white hover:bg-cobalt-600">Solicitar demo</a>
              <button type="button" onClick={() => setLoginOpen(true)} className={secondary}>Iniciar sesión</button>
            </div>
          </div>
          <StatusBoardPreview />
        </section>

        <section id="funciones" aria-labelledby="funciones-title" className="border-t border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
          <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8">
            <h2 id="funciones-title" className="max-w-2xl text-balance text-3xl font-semibold tracking-tight sm:text-4xl">
              Lo que hoy revisas a mano, en un solo lugar
            </h2>
            <dl className="mt-12 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, text }) => (
                <div key={title} className="border-t border-slate-200 pt-5 dark:border-slate-800">
                  <dt className="flex items-center gap-2.5 font-semibold">
                    <Icon size={18} className="text-cobalt-500 dark:text-cobalt-400" aria-hidden="true" />
                    {title}
                  </dt>
                  <dd className="mt-2 leading-relaxed text-slate-600 dark:text-slate-400">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section id="demo" aria-labelledby="demo-title" className="mx-auto grid max-w-6xl gap-12 px-5 py-20 sm:px-8 lg:grid-cols-[0.9fr_1.1fr]">
          <div className="max-w-md">
            <h2 id="demo-title" className="text-balance text-3xl font-semibold tracking-tight sm:text-4xl">Pide una demo con tus propios servicios</h2>
            <p className="mt-4 leading-relaxed text-slate-600 dark:text-slate-400">
              Cuéntanos qué necesitas vigilar y te mostramos PyOps funcionando con tus sitios en 30 minutos.
            </p>
            <h3 className="mt-10 text-sm font-semibold text-slate-500 dark:text-slate-400">Qué pasa después</h3>
            <ol className="mt-4 space-y-4">
              {["Revisamos tu mensaje.", "Te escribimos en menos de 2 días hábiles para agendar.", "Hacemos la demo por videollamada."].map((step, i) => (
                <li key={step} className="flex gap-4">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-slate-300 text-sm font-medium tabular-nums dark:border-slate-700">
                    {i + 1}
                  </span>
                  <span className="pt-0.5">{step}</span>
                </li>
              ))}
            </ol>
          </div>
          <DemoRequestForm />
        </section>
      </main>

      <footer className="border-t border-slate-200 dark:border-slate-800">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-sm text-slate-500 sm:px-8 dark:text-slate-400">
          <Logo />
          <p>
            Proyecto de portafolio.{" "}
            <a href="https://github.com/L-R0QU3/pyops-platform" className="underline hover:text-slate-900 dark:hover:text-white">Código en GitHub</a>
          </p>
        </div>
      </footer>

      <LoginDialog open={loginOpen} onClose={closeLogin} onSuccess={onLoggedIn} />
    </div>
  );
}
