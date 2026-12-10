# Arquitectura

Dos aplicaciones en un mismo repositorio, más PostgreSQL:

```
Navegador ─▶ frontend/ (React SPA) ──fetch /api/v1──▶ backend/ (FastAPI) ─▶ PostgreSQL 16
              │  desarrollo/Docker: proxy de Vite      │
              │  producción: VITE_API_URL              ├─ planificador interno (APScheduler)
                                                       └─ POST /internal/run-due (cron externo opcional)
```

## Backend (`backend/app/`)

| Carpeta | Responsabilidad |
|---|---|
| `api/` | Rutas FastAPI (`/api/v1/...`), validación de entrada y permisos por rol (`deps.py`: token, revocación, roles). |
| `services/` | Reglas de negocio: activos, monitores, automatizaciones, dashboard, auditoría. |
| `repositories/` | Consultas SQLAlchemy reutilizables (listados con filtros y paginación). |
| `models/` | Tablas: usuarios y roles, activos, monitores y resultados, eventos y alertas, tareas y ejecuciones, auditoría, tokens revocados, solicitudes de demo. |
| `schemas/` | Modelos Pydantic de entrada y salida. |
| `monitoring/` | Motor de comprobaciones HTTP/HTTPS/TCP (`engine.py`), política anti-SSRF (`policy.py`), máquina de estados de transiciones (`transitions.py`). |
| `automation/` | Registro de tareas predefinidas, ejecución con reclamo en BD (`SKIP LOCKED` + arrendamiento) y manejadores. |
| `core/` | Configuración (`pydantic-settings`), seguridad (JWT, Argon2), limitadores de frecuencia, IP del cliente tras proxies. |
| `scripts/` | `create_admin` y `seed_demo_data`. |

Flujo de una comprobación: el planificador reclama la tarea vencida → el motor resuelve el destino y lo valida contra la
política SSRF → registra un `CheckResult` → `classify_transition` decide si hubo cambio de estado → solo entonces crea
`Event` + `Alert` y lo audita.

## Frontend (`frontend/src/`)

| Carpeta | Responsabilidad |
|---|---|
| `pages/` | Landing pública (`LandingPage`) con login en diálogo y formulario de demo. |
| `features/` | Una carpeta por pantalla (dashboard, activos, monitores, alertas, eventos, historial, automatizaciones, auditoría, usuarios, perfil, solicitudes de demo) más `auth/` y `theme/`. |
| `services/` | Cliente HTTP (`http.ts`: token, errores, `VITE_API_URL`) y funciones por recurso. |
| `layouts/`, `components/` | Menú lateral colapsable, cabecera, badges de estado, paginación, diálogos. |

Estado del servidor con TanStack Query; sesión en `AuthContext` (token en `sessionStorage`); tema en `ThemeContext`
(clase `dark` en `<html>`, preferencia en `localStorage`).

## Despliegue

Docker Compose en local (sin volúmenes de código: `docker compose up -d --build` tras cada cambio). Para la demo
pública: Vercel (frontend), Render (API en Docker) y Supabase (PostgreSQL); ver [DEPLOYMENT.md](DEPLOYMENT.md).
