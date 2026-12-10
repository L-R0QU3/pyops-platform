# AI_HANDOFF — PyOps
**Proyecto:** plataforma Full Stack de monitoreo y automatización TI (portafolio). Autor: Luis Diego Roque Moya, GitHub `L-R0QU3`. Se desarrolla en `C:\Proyectos\pyops`, se abre en VS Code, frontend con **pnpm**.
**Última fase completada:** FASE 6 (automatizaciones y auditoría). **Próxima tarea concreta:** FASE 7 — calidad y cierre.

## Stack y versiones (instaladas y probadas)
Python 3.12.3 · FastAPI 0.163.1 · SQLAlchemy 2.0.57 · Alembic 1.20.1 · psycopg 3.3.9 · Pydantic 2.14.3 · APScheduler 3.11.3 · PyJWT 2.15.1 · argon2-cffi 25.1.0 · pytest 9.2.0 · PostgreSQL 16 · Node 22 · pnpm 12.21 · React 19.3 · Vite 8.3 · TypeScript 7.0 · Tailwind 4.3 · Vitest 5.1.

## Estructura real
backend/app/{core/config.py, db/base.py, db/session.py, models/{enums,user,asset,monitor,incident}.py, main.py}; carpetas vacías con `__init__.py`: api/v1, schemas, services, repositories, monitoring, automation, tasks. backend/alembic/versions/ed53f8674878_initial_schema.py. backend/tests/{conftest,test_foundation}.py.
frontend/src/{App.tsx, main.tsx, layouts/AppLayout.tsx, pages/{HomePage,PlaceholderPage}.tsx, services/api.ts, App.test.tsx}.
Raíz: docker-compose.yml, .env.example, docs/, README.md.

## Terminado
FASES 1–6. Detalle de FASE 6 (leer DECISIONS 41–50, `docs/API.md` «Automatizaciones» y SECURITY «Automatizaciones y auditoría» antes de tocar esto):
- Backend: `automation/{types,registry,handlers,runner,runtime}.py` (catálogo cerrado; el ejecutor lanza tareas en segundo plano), `services/automations.py` (CRUD, reclamo SKIP LOCKED con arrendamiento, `finish_run`, `ensure_default_tasks`), `schemas/automation.py`, `api/v1/automations.py`, `api/v1/audit.py` + `repositories/audit.py` + `schemas/audit.py` + `services/audit_labels.py`. El planificador (`monitoring/scheduler.py`) ahora tiene UN trabajo `run_automations`; el monitoreo es la tarea `run_due_checks`. `main.py` (`lifespan`) asegura las tareas predefinidas y apaga los ejecutores.
- Migración `c8d9e0f1a2b3` (tabla `automation_runs`, restricciones, siembra de 3 tareas; la limpieza deshabilitada). Config nueva: `AUTOMATION_TICK_SECONDS`, `MAX_AUTOMATION_TASKS`, `AUTOMATION_RUN_RATE_PER_MINUTE`, `CLEANUP_BATCH_SIZE` (`MONITOR_TICK_SECONDS` ya no existe).
- Frontend: `services/{automations,audit}.ts`, `features/automations/{AutomationsPage,AutomationFormDialog}.tsx` (formulario generado desde `/automations/types`), `features/audit/AuditPage.tsx`, `components/ResultBadge.tsx`, `utils/format.ts::formatFrequency`, `apiFetch` admite 204, «Auditoría» solo visible/accesible para administradores.
- Pruebas: backend 432 (Py 3.12 y 3.14), frontend 135; lint y build OK. Tests con DB: nunca dejar una `SessionLocal()` abierta (bloquea el `TRUNCATE` del autouse; una prueba lo colgó).
## Pendiente
**FASE 7 — Calidad y cierre** (el MVP está funcionalmente completo). Sugerencias, por prioridad:
1. **Revisión contra los 18 criterios de aceptación** del Prompt Maestro (sección 14) con evidencia por criterio; marcar lo que no se cumpla como pendiente real.
2. **Seguridad pendiente conocida:** ~~límite de intentos de login~~ y ~~revocación de tokens / logout en servidor~~ HECHOS en FASE 7 (`api/v1/auth.py`, `models/token.py`, migraciones `d9e0f1a2b3c4` y `e0f1a2b3c4d5`, `tests/test_login_security.py`, `tests/test_profile.py`; pantalla `features/profile/ProfilePage.tsx` en `/profile`; backend 463 pruebas, frontend 145). ~~Pantalla Configuración~~ → «Mi perfil» HECHA. También HECHO: datos de demo (`app/scripts/seed_demo_data.py`), despliegue Vercel+Render+Supabase (`docs/DEPLOYMENT.md`, `VITE_API_URL`, `CORS_ORIGIN_REGEX`, `TRUSTED_PROXY_HOPS`, `POST /internal/run-due` con `CRON_SECRET`, `DEMO_ACCOUNTS`), responsive (menú hamburguesa en `AppLayout`, `min-w-0` para que las tablas se desplacen, padding base de tablas en `index.css`). Después: landing pública (`pages/LandingPage.tsx`, `features/landing/`), solicitudes de demo (`api/v1/demo_requests.py`, migración `f1a2b3c4d5e6`, bandeja en `/demo-requests` solo admin) y modo oscuro (`features/theme/`, `@custom-variant dark` en `index.css`). Nuevas dependencias de frontend: `@fontsource-variable/ibm-plex-sans`, `@fontsource/ibm-plex-mono`. Backend 495 pruebas, frontend 168. Queda: unificar errores de `users.py` con `DomainError`, cabeceras de seguridad, revisar CORS/producción (`ENVIRONMENT=production`: separar config, desactivar `/docs` si se desea), auditar dependencias (`pip-audit`, `pnpm audit`).
3. **Pantalla «Configuración»** (hoy marcador): decidir su alcance real (p. ej. perfil propio + cambio de contraseña) o retirarla del menú.
4. **UX y responsive:** revisión manual en navegador y móvil (nunca se ha hecho por el asistente); accesibilidad básica; considerar pruebas E2E con Playwright.
5. **Documentación final:** `docs/ARCHITECTURE.md` está desactualizado (describe solo la FASE 1) → reescribirlo con el estado real; README con capturas (pedirlas al autor), `.env.example` revisados, `docs/TESTING.md` coherente.
6. **Docker:** el autor lo usa y valida (WSL); considerar `docker-compose.prod.yml` y build de producción del frontend (hoy corre `pnpm dev`).
7. Ideas futuras anotadas en `docs/ROADMAP.md` (incluida la de «3 fallos consecutivos»).
## Errores/limitaciones conocidos
- Operativo: el backend arranca el planificador (`SCHEDULER_ENABLED=true` por defecto). Con Docker, `docker compose up --build` aplica la migración nueva al iniciar (el Dockerfile ejecuta `alembic upgrade head`).
- Las pruebas necesitan PostgreSQL (`pyops_test`) y `openssl` (2 pruebas TLS se omiten sin él).
- Docker Compose: el autor reporta que funciona en WSL Ubuntu (proyecto en C:\Proyectos\pyops, `.env` en la raíz). El asistente anterior NO lo ejecutó. **No sobrescribir `.env` ni `docker-compose.yml` del autor**: entregar cambios como archivos sueltos/parche.
- Entorno del autor: Windows + PowerShell 5 (sin `&&`), Python 3.14 global, terminal Ubuntu/WSL disponible. Usar `python -m alembic` y `python -m uvicorn`. Un primer intento del autor en PowerShell falló por no crear/activar el venv (el `&&` del README antiguo no funciona en PowerShell); README corregido.
- Backend verificado con Python 3.12.3 y 3.14.6 (2/2 pruebas al momento de la verificación).
- Frontend en Docker corre `pnpm dev` (no build de producción).
- `ALLOW_PRIVATE_TARGETS` existe en config pero aún no se usa.

## Comandos (ver README) y reglas de continuación
0. Pide al autor confirmar que `python -m alembic upgrade head` y `/api/v1/health` funcionan en su máquina antes de empezar la FASE 2.
1. Antes de tocar nada: `cd backend && python -m pytest -q` y `cd frontend && pnpm test` (BD `pyops_test` requerida).
2. NO recrear modelos, config ni migración inicial; cualquier cambio de esquema = nueva migración Alembic (`alembic revision --autogenerate`).
3. NO rehacer nada de las FASES 1–6: existe y tiene pruebas. No relajar la política SSRF, la regla «un evento solo por transición» ni el catálogo cerrado de automatizaciones sin justificarlo en DECISIONS.md. FASE 7: ver «Pendiente».
4. Tras instalar cada parche, con Docker el autor debe reconstruir (`docker compose up --build`).
5. Actualizar este archivo y ROADMAP.md al terminar cada fase. No marcar nada como terminado sin ejecutarlo.
