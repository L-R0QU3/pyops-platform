# PyOps — Plataforma de Automatización y Monitoreo TI

Proyecto de portafolio Full Stack (no es un producto empresarial certificado ni apto para infraestructura crítica).
Centraliza inventario de equipos TI, monitoreo de servicios, historial, eventos/alertas, automatizaciones y auditoría.

## Estado real del proyecto

| Fase | Estado |
|---|---|
| 0 Inspección y planificación | Completada |
| 1 Fundamentos (backend, frontend, PostgreSQL, Alembic, Docker) | Completada, con Docker **sin probar** (ver limitaciones) |
| 2 Autenticación y dashboard | Completada |
| 3 Activos TI | Completada |
| 4 Monitoreo | Completada |
| 5 Eventos y alertas | Completada |
| 6 Automatizaciones y auditoría | Completada |
| 7 Calidad y cierre | Pendiente |

Hoy funciona: API FastAPI con `/api/v1/health` (comprueba PostgreSQL), 9 tablas con migración Alembic, frontend con navegación y página de estado conectada a la API.
También funciona: login/logout, JWT, roles (admin/técnico/consulta), gestión de usuarios por API y rutas protegidas en el frontend.
Dashboard con indicadores reales (con estados vacíos mientras no existan datos) y pantalla de gestión de usuarios para administradores.
Inventario de activos TI: alta, edición, búsqueda, filtros, orden, paginación, archivado/restauración e historial de cambios.
Monitoreo de servicios HTTP/HTTPS/TCP en segundo plano con historial, estadísticas y protección SSRF (ver docs/SECURITY.md).
Eventos por cambio de estado (solo transiciones), alertas INFO/WARNING/CRITICAL con estado leído/no leído, historial global e indicador de notificaciones.
Automatizaciones: tareas predefinidas y seguras (comprobación de monitores, limpieza de registros antiguos, resumen de disponibilidad) con historial de ejecuciones, y pantalla de Auditoría (solo administradores).
**Aún no existe**: monitores, alertas, automatizaciones (esas rutas del frontend son marcadores de posición).

## Tecnologías
Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Pytest · React 19, TypeScript, Vite, Tailwind 4, React Router, TanStack Query, Recharts, Lucide · pnpm · Docker Compose.

## Requisitos
- Python 3.12 o superior (verificado con 3.12.3 y 3.14.6).
- Node 22+ y pnpm (`npm i -g pnpm`).
- PostgreSQL 16 (instalado en Windows, o en Ubuntu/WSL con `sudo apt install postgresql` y `sudo service postgresql start`).
- Docker es **opcional** (ver más abajo); no hace falta para desarrollar.

## 1. Base de datos (una sola vez)
Edita `scripts/setup-db.sql` (cambia la contraseña) y ejecútalo:
```
psql -U postgres -f scripts/setup-db.sql
```
Crea el usuario `pyops` y las bases `pyops` y `pyops_test`.

## 2. Backend
### Windows PowerShell
PowerShell 5 **no acepta `&&`**: escribe cada comando por separado.
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
copy .env.example .env
```
Si `Activate.ps1` da error de permisos: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
Edita `backend/.env`: pon tu contraseña en `DATABASE_URL` y genera `SECRET_KEY` con
`python -c "import secrets; print(secrets.token_urlsafe(48))"`.
```powershell
python -c "import fastapi, sqlalchemy, alembic; print('dependencias OK')"
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```
Usa siempre `python -m alembic` / `python -m uvicorn` (así no depende del PATH). Docs: http://localhost:8000/docs · Salud: http://localhost:8000/api/v1/health

### Ubuntu / WSL
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

### Crear el primer administrador
Tras `alembic upgrade head` (siembra los roles), crea tu usuario administrador. La contraseña se pide por teclado (mín. 10 caracteres con mayúsculas, minúsculas y números). Usa un correo con dominio real, no `.local`.
```
python -m app.scripts.create_admin --email tu@correo.com --name "Tu Nombre"
```
Con Docker Compose:
```
docker compose exec backend python -m app.scripts.create_admin --email tu@correo.com --name "Tu Nombre"
```
Si hay cambios de código con Docker: `docker compose up --build` (las imágenes copian el código; no hay volúmenes).

## 3. Frontend (otra terminal)
```
cd frontend
pnpm install
pnpm dev
```
http://localhost:5173

## Monitoreo: variables opcionales (en `.env` del backend o en `environment:` del servicio backend)
Todas tienen valor por defecto; **no hace falta configurar nada** para empezar.
| Variable | Por defecto | Para qué |
|---|---|---|
| `ALLOW_PRIVATE_TARGETS` | `false` | `true` permite monitorear loopback y redes privadas (tu LAN). Metadatos cloud y link-local siguen bloqueados. Solo para entornos confiables |
| `MONITOR_ALLOWED_HOSTS` | vacío | Lista separada por comas (`ejemplo.com, *.empresa.cl, 10.0.0.0/24`): si se define, solo esos destinos |
| `SCHEDULER_ENABLED` | `true` | `false` desactiva las comprobaciones en segundo plano |
| `AUTOMATION_TICK_SECONDS` | `5` | Cada cuánto el planificador busca tareas vencidas (incluida la comprobación de monitores) |

Dentro de Docker, `127.0.0.1` es el propio contenedor: para vigilar algo de tu PC usa `host.docker.internal` con `ALLOW_PRIVATE_TARGETS=true`.

### Migración de la FASE 6
`alembic upgrade head` crea `automation_runs` y siembra tres tareas. Con Docker Compose se aplica sola al reiniciar el backend. **La limpieza de registros nace deshabilitada**: el administrador decide cuándo activarla (haz copia de seguridad antes: el borrado es irreversible).

## Docker (opcional)
El autor reporta que funciona en WSL Ubuntu; no ha sido ejecutado por el asistente que escribió estos archivos. No es necesario para desarrollar.
```
copy .env.example .env
docker compose up --build
```

## Pruebas
```bash
cd backend ; python -m pytest -q      # requiere la BD pyops_test
cd frontend ; pnpm test
```
Resultados reales en [docs/TESTING.md](docs/TESTING.md).

## Documentación
`docs/AI_HANDOFF.md` (continuidad entre IAs), `ROADMAP.md`, `ARCHITECTURE.md`, `DATABASE.md`, `SECURITY.md`, `TESTING.md`, `DECISIONS.md`.

## Limitaciones conocidas
- `docker compose`: funcionamiento reportado por el autor en WSL; no verificado por el asistente.
- Sin límite de intentos de login ni revocación de tokens (ver docs/SECURITY.md).
