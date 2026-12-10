import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity, Bell, Boxes, CalendarClock, CircleUser, History, Inbox, LayoutDashboard, ListChecks, LogOut, Menu, ShieldCheck, Users, X,
} from "lucide-react";
import { useAuth } from "../features/auth/context";
import { useUnreadAlerts } from "../hooks/useUnreadAlerts";
import { ROLE_LABELS, type Role } from "../services/auth";
import ThemeToggle from "../features/theme/ThemeToggle";

const items: { to: string; label: string; icon: typeof Users; roles?: Role[] }[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/assets", label: "Activos TI", icon: Boxes },
  { to: "/monitors", label: "Monitoreo", icon: Activity },
  { to: "/history", label: "Historial", icon: History },
  { to: "/events", label: "Eventos", icon: ListChecks },
  { to: "/alerts", label: "Alertas", icon: Bell },
  { to: "/automations", label: "Automatizaciones", icon: CalendarClock },
  { to: "/audit", label: "Auditoría", icon: ShieldCheck, roles: ["admin"] },
  { to: "/users", label: "Usuarios", icon: Users, roles: ["admin"] },
  { to: "/demo-requests", label: "Solicitudes de demo", icon: Inbox, roles: ["admin"] },
  { to: "/profile", label: "Mi perfil", icon: CircleUser },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const unread = useUnreadAlerts();
  const [menuOpen, setMenuOpen] = useState(false);
  const openButton = useRef<HTMLButtonElement>(null);
  const visible = items.filter((i) => !i.roles || (user && (user.role === "admin" || i.roles.includes(user.role))));

  // Escape cierra el menú y devuelve el foco al botón que lo abrió.
  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMenuOpen(false);
        openButton.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 dark:bg-ink dark:text-slate-100">
      {/* Fondo oscuro del menú móvil: al pulsarlo se cierra. */}
      {menuOpen && (
        <div aria-hidden="true" onClick={() => setMenuOpen(false)} className="fixed inset-0 z-30 bg-black/50 md:hidden" />
      )}

      {/* Escritorio (md+): barra fija. Móvil: panel deslizante que se abre con el botón ☰. */}
      <aside
        id="main-menu"
        className={`fixed inset-y-0 left-0 z-40 w-64 shrink-0 overflow-y-auto bg-slate-900 p-4 text-slate-200 transition-transform duration-200 motion-reduce:transition-none
          dark:border-r dark:border-slate-800 dark:bg-slate-950
          md:visible md:static md:w-60 md:translate-x-0
          ${menuOpen ? "visible translate-x-0" : "invisible -translate-x-full"}`}
      >
        <div className="mb-6 flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">PyOps</h1>
          <button
            type="button"
            onClick={() => setMenuOpen(false)}
            aria-label="Cerrar menú"
            className="rounded p-1 text-slate-300 hover:bg-slate-800 md:hidden"
          >
            <X size={20} />
          </button>
        </div>
        <nav className="space-y-1" aria-label="Principal">
          {visible.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setMenuOpen(false)} // al navegar, el menú móvil se cierra solo
              className={({ isActive }) =>
                `flex items-center gap-2 rounded px-3 py-2 text-sm ${isActive ? "bg-slate-700 text-white dark:bg-slate-800" : "hover:bg-slate-800 dark:hover:bg-slate-900"}`
              }
            >
              <Icon size={16} /> {label}
              {to === "/alerts" && unread > 0 && (
                <span aria-label={`${unread} alertas sin leer`} className="ml-auto rounded-full bg-red-600 px-2 py-0.5 text-xs font-semibold text-white">
                  {unread > 99 ? "99+" : unread}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
      </aside>

      {/* min-w-0: sin esto, una tabla ancha estira toda la página en lugar de desplazarse dentro de su contenedor. */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 md:px-8 dark:border-slate-800 dark:bg-slate-900">
          <button
            ref={openButton}
            type="button"
            onClick={() => setMenuOpen(true)}
            aria-label="Abrir menú"
            aria-controls="main-menu"
            aria-expanded={menuOpen}
            className="rounded p-1.5 text-slate-700 hover:bg-slate-100 md:hidden dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Menu size={22} />
          </button>
          <span className="font-semibold md:hidden">PyOps</span>
          {unread > 0 && (
            <NavLink to="/alerts" aria-label={`Ver ${unread} alertas sin leer`} className="relative rounded p-1.5 text-slate-700 hover:bg-slate-100 md:hidden dark:text-slate-200 dark:hover:bg-slate-800">
              <Bell size={20} />
              <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-red-600" />
            </NavLink>
          )}
          <div className="ml-auto flex min-w-0 items-center gap-2 md:gap-4">
            <ThemeToggle />
            {user && (
              <span className="hidden truncate text-sm text-slate-600 sm:inline dark:text-slate-400">
                {user.full_name} · <span className="font-medium">{ROLE_LABELS[user.role]}</span>
              </span>
            )}
            <button
              type="button"
              onClick={() => void logout()}
              aria-label="Cerrar sesión"
              className="flex shrink-0 items-center gap-1 rounded border border-slate-300 px-3 py-1 text-sm hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <LogOut size={14} /> <span className="hidden sm:inline">Cerrar sesión</span>
            </button>
          </div>
        </header>
        <main className="flex-1 p-4 md:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
