# PyOps

**Monitoreo inteligente para equipos de TI.** PyOps vigila tus sitios y servicios cada minuto, avisa cuando algo falla y
guarda la ficha de cada equipo de la empresa: inventario, monitoreo, alertas, automatizaciones y auditoría en una sola
aplicación web.

> **Demo online próximamente.** Mientras tanto puedes probarla en tu equipo en unos minutos con Docker
> ([instrucciones](#probar-en-local-con-docker)). La guía de despliegue (Vercel + Render + Supabase) ya está en
> [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

Proyecto de portafolio full stack: FastAPI + PostgreSQL + React. No es un producto certificado para infraestructura crítica.

---

## Video de demostración

[![Ver el video de demostración de PyOps (1 minuto)](docs/screenshots/01-dashboard-claro.png)](docs/video/pyops-demo.mp4)

*Clic en la imagen para ver el recorrido de un minuto: landing → inicio de sesión → dashboard → alta de un activo →
alerta crítica y monitor afectado.* Archivo: [`docs/video/pyops-demo.mp4`](docs/video/pyops-demo.mp4).

<!--
  Para que el video se reproduzca dentro del README: edita este archivo en github.com, arrastra
  docs/video/pyops-demo.mp4 a esta línea y guarda. GitHub sube el video y escribe un enlace
  https://github.com/user-attachments/assets/... que se muestra como reproductor. Pégalo aquí:
-->

## Qué hace

- **Monitoreo HTTP, HTTPS y TCP** en segundo plano, con historial, disponibilidad y tiempos de respuesta. Distingue
  entre en línea, lento (umbral configurable), caído y sin datos.
- **Eventos y alertas sin ruido:** solo se genera una alerta cuando un servicio cambia de estado (INFO, WARNING,
  CRITICAL), con bandeja de leídas/no leídas.
- **Inventario de activos TI:** routers, switches, servidores y PCs con IP, fabricante, garantía y responsable; búsqueda,
  filtros, archivado e historial de cambios. Cada monitor puede vincularse a un activo.
- **Automatizaciones seguras:** tareas predefinidas y programables (comprobación de monitores, resumen de disponibilidad,
  limpieza de registros) con historial de ejecuciones. No ejecuta comandos ni código arbitrario.
- **Auditoría:** quién hizo qué y cuándo, sin guardar nunca contraseñas ni tokens.
- **Roles:** administrador, técnico y consulta, comprobados en el backend en cada petición.
- **Página pública** con formulario «Solicitar demo» y bandeja de solicitudes para administradores.
- **Modo claro y oscuro** (la preferencia se recuerda), diseño adaptable a móvil.

## Capturas

| Modo claro | Modo oscuro |
|---|---|
| ![Dashboard con indicadores y disponibilidad por hora](docs/screenshots/01-dashboard-claro.png) | ![Detalle de un monitor con tiempos de respuesta](docs/screenshots/05-detalle-monitor-oscuro.png) |
| **Dashboard** | **Detalle de un monitor** |
| ![Inventario de activos TI](docs/screenshots/02-activos-claro.png) | ![Eventos por cambio de estado](docs/screenshots/06-eventos-oscuro.png) |
| **Activos TI** | **Eventos** |
| ![Listado de monitores](docs/screenshots/03-monitoreo-claro.png) | ![Automatizaciones y su historial](docs/screenshots/07-automatizaciones-oscuro.png) |
| **Monitoreo** | **Automatizaciones** |
| ![Bandeja de alertas](docs/screenshots/04-alertas-claro.png) | ![Perfil y cambio de contraseña](docs/screenshots/08-perfil-oscuro.png) |
| **Alertas** | **Mi perfil** |

## Probar en local con Docker

Requisitos: Docker Engine con Docker Compose y Git. Probado en Windows 11 con WSL2 (Ubuntu) y Docker Engine instalado
dentro de WSL.

```bash
# 1. Clonar (en WSL puede ser /mnt/c/Proyectos o, más rápido, una carpeta de Linux como ~/proyectos)
git clone https://github.com/L-R0QU3/pyops-platform.git
cd pyops-platform

# 2. Variables de entorno: copia el ejemplo y cambia SECRET_KEY (y si quieres POSTGRES_PASSWORD)
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # pega el resultado en SECRET_KEY dentro de .env

# 3. Levantar PostgreSQL, backend y frontend (aplica las migraciones al arrancar)
docker compose up -d --build

# 4. Cargar los datos de demostración (solo funciona con la base vacía; nunca borra nada)
docker compose exec backend python -m app.scripts.seed_demo_data --password 'DemoPyOps2026'
```

Abre **http://localhost:5173** y pulsa «Iniciar sesión». La API queda en http://localhost:8000 y su documentación
interactiva en http://localhost:8000/docs.

### Cuenta demo

| Correo | Contraseña | Rol | Qué puede hacer |
|---|---|---|---|
| `ana.rojas@pyops.dev` | `DemoPyOps2026` | Consulta | Ver todo el panel (solo lectura) |

Los datos de demostración también crean un administrador (`admin@pyops.dev`) y dos técnicos
(`maria.gonzalez@pyops.dev`, `carlos.munoz@pyops.dev`) con la misma contraseña, para probar todos los roles **en tu
equipo**. Si antes creaste tu propio `admin@pyops.dev`, el script lo reutiliza y conserva tu contraseña.

### Comandos útiles

```bash
docker compose logs -f backend                    # ver logs de la API y del planificador
docker compose up -d --build                      # tras cambiar código (las imágenes copian el código; no hay volúmenes)
docker compose exec backend python -m app.scripts.create_admin --email tu@correo.com --name "Tu Nombre"
docker compose down                               # detener (conserva los datos)
docker compose down -v                            # detener y BORRAR la base de datos
```

Para desarrollar sin Docker (backend con venv y `uvicorn --reload`, frontend con `pnpm dev`), ver
[docs/TESTING.md](docs/TESTING.md) y los `.env.example` de `backend/` y `frontend/`.

## Arquitectura

```
 Navegador ── React SPA (Vite) ──/api/v1──▶ FastAPI ──▶ services ──▶ repositories ──▶ SQLAlchemy ──▶ PostgreSQL
                                              │
                                              ├─ monitoring/  motor HTTP/TCP + política anti-SSRF + máquina de estados
                                              └─ automation/  planificador (APScheduler) + tareas predefinidas
```

- **Backend por capas:** `api` (validación y permisos) → `services` (reglas de negocio) → `repositories` (consultas) →
  `models`. Migraciones con Alembic.
- **Planificador seguro con varios procesos:** cada tarea se reclama en PostgreSQL con `FOR UPDATE SKIP LOCKED` y un
  arrendamiento, así nunca se ejecuta dos veces. En servicios que se duermen (Render gratis) un cron externo puede
  disparar el ciclo con `POST /api/v1/internal/run-due`.
- **Alertas por transición:** una máquina de estados decide si un resultado cambia el estado del servicio; solo entonces
  crea un evento y una alerta.
- **Seguridad:** JWT con revocación al cerrar sesión, bloqueo temporal tras intentos fallidos, cambio de contraseña que
  cierra las demás sesiones, contraseñas con Argon2, protección SSRF en los monitores (bloquea redes privadas y
  metadatos de la nube) y auditoría de cada cambio. Detalle en [docs/SECURITY.md](docs/SECURITY.md).

Más detalle en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) y las decisiones razonadas en
[docs/DECISIONS.md](docs/DECISIONS.md).

## Stack

| Capa | Tecnologías |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, APScheduler, httpx, PyJWT, Argon2 |
| Base de datos | PostgreSQL 16 |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, React Router, Recharts, Lucide, IBM Plex |
| Pruebas | Pytest (495 pruebas contra PostgreSQL real), Vitest + Testing Library (168), Playwright para capturas y video |
| Infraestructura | Docker Compose; preparado para Vercel (frontend), Render (API) y Supabase (BD) |

## Estructura

```
backend/   API FastAPI: app/{api,services,repositories,models,schemas,monitoring,automation,scripts}, tests/, alembic/
frontend/  SPA React: src/{pages,features,components,layouts,services,hooks}
docs/      arquitectura, API, base de datos, seguridad, pruebas, despliegue, decisiones, capturas y video
scripts/   capture_media.py (capturas y video con Playwright), setup-db.sql
```

## Pruebas

```bash
cd backend && python -m pytest -q     # necesita PostgreSQL con la base pyops_test (ver docs/TESTING.md)
cd frontend && pnpm test && pnpm lint && pnpm build
```

## Regenerar capturas y video

Con la app levantada y los datos de demostración cargados:

```bash
sudo apt install -y python3-venv ffmpeg
python3 -m venv ~/.venvs/pyops-media && source ~/.venvs/pyops-media/bin/activate
pip install playwright==1.65.3 && python -m playwright install --with-deps chromium
PYOPS_PASSWORD='DemoPyOps2026' python scripts/capture_media.py     # --only shots | --only video | --hidpi
```

## Documentación

[API](docs/API.md) · [Arquitectura](docs/ARCHITECTURE.md) · [Base de datos](docs/DATABASE.md) ·
[Seguridad](docs/SECURITY.md) · [Pruebas](docs/TESTING.md) · [Despliegue](docs/DEPLOYMENT.md) ·
[Decisiones](docs/DECISIONS.md) · [Hoja de ruta](docs/ROADMAP.md)

## Autor

Roque ([@L-R0QU3](https://github.com/L-R0QU3)). Proyecto de portafolio.
