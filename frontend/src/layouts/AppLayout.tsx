import { NavLink, Outlet } from "react-router-dom";
import { Activity, Bell, Boxes, CalendarClock, History, LayoutDashboard, ListChecks, LogOut, Settings, ShieldCheck, Users } from "lucide-react";
import { useAuth } from "../features/auth/context";
import { useUnreadAlerts } from "../hooks/useUnreadAlerts";
import { ROLE_LABELS, type Role } from "../services/auth";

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
  { to: "/settings", label: "Configuración", icon: Settings },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const unread = useUnreadAlerts();
  const visible = items.filter((i) => !i.roles || (user && (user.role === "admin" || i.roles.includes(user.role))));

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="w-60 shrink-0 bg-slate-900 p-4 text-slate-200">
        <h1 className="mb-6 text-xl font-semibold text-white">PyOps</h1>
        <nav className="space-y-1" aria-label="Principal">
          {visible.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2 rounded px-3 py-2 text-sm ${isActive ? "bg-slate-700 text-white" : "hover:bg-slate-800"}`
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
      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-end gap-4 border-b border-slate-200 bg-white px-8 py-3">
          {user && (
            <span className="text-sm text-slate-600">
              {user.full_name} · <span className="font-medium">{ROLE_LABELS[user.role]}</span>
            </span>
          )}
          <button
            type="button"
            onClick={() => void logout()}
            className="flex items-center gap-1 rounded border border-slate-300 px-3 py-1 text-sm hover:bg-slate-100"
          >
            <LogOut size={14} /> Cerrar sesión
          </button>
        </header>
        <main className="flex-1 p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
