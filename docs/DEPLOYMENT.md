# Despliegue de la demo pública

Arquitectura recomendada (todo en planes gratuitos):

```
Navegador ──► Vercel (frontend estático, React)
                 │  fetch https://<api>.onrender.com/api/v1/...
                 ▼
            Render (backend FastAPI en Docker) ◄── cron-job.org cada 10 min (POST /api/v1/internal/run-due)
                 │  postgresql+psycopg://… (session pooler, SSL)
                 ▼
            Supabase (PostgreSQL 16+)
```

## Por qué esta combinación

| Pieza | Opción | Motivo |
|---|---|---|
| Base de datos | **Supabase** (no Render Postgres) | La Postgres gratuita de Render **caduca a los 30 días** (luego 14 días de gracia y se borra). Supabase gratis no caduca; solo **pausa el proyecto tras 7 días con poca actividad**, y el propio monitoreo de PyOps consulta la BD constantemente, así que no llega a pausarse mientras el backend funcione. |
| Backend | **Render**, Web Service con Docker | Usa el mismo `backend/Dockerfile` que ya funciona en tu WSL. Aplica las migraciones en cada arranque. |
| Frontend | **Vercel** | Sitio estático con CDN; no se duerme. |
| Planificador | **Cron externo → `/internal/run-due`** | Ver la sección «El planificador y el plan gratuito de Render». |

---

## 0. Antes de empezar

1. Sube el proyecto a GitHub (Render y Vercel despliegan desde el repo).
2. Genera dos secretos (en WSL):
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # → SECRET_KEY
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # → CRON_SECRET
   ```
   Guárdalos en tu gestor de contraseñas. **No los subas al repo.**

## 1. Base de datos en Supabase

1. Crea una cuenta en https://supabase.com → **New project**. Elige una región cercana a la de Render (p. ej. *East US* si Render va en *Ohio/Virginia*). Pon una contraseña de BD **sin caracteres especiales** raros (o tendrás que codificarlos en la URL; ver abajo).
2. En el proyecto, pulsa **Connect** → pestaña de cadenas de conexión → **Session pooler** (puerto 5432, host `aws-…pooler.supabase.com`).
   - **No uses la «Direct connection»** (`db.<ref>.supabase.co`): es solo IPv6 y Render no puede alcanzarla.
   - **No uses el «Transaction pooler»** (puerto 6543): está pensado para funciones serverless; PyOps es un proceso persistente con pool propio.
3. Convierte la cadena al formato de SQLAlchemy + psycopg y añade SSL:
   ```
   # Lo que copia Supabase:
   postgresql://postgres.abcd1234:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:5432/postgres
   # Lo que pones en DATABASE_URL:
   postgresql+psycopg://postgres.abcd1234:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```
   Si la contraseña tiene `@ : / ? # %`, codifícala: `python3 -c "from urllib.parse import quote; print(quote('p@ss:w0rd', safe=''))"`.

No hace falta crear tablas a mano: el backend ejecuta `alembic upgrade head` al arrancar.

## 2. Backend en Render

1. https://render.com → **New** → **Web Service** → conecta el repo de GitHub.
2. Configuración:
   | Campo | Valor |
   |---|---|
   | Language / Runtime | **Docker** |
   | Root Directory | `backend` |
   | Dockerfile Path | `./Dockerfile` (relativo a `backend`) |
   | Instance Type | **Free** |
   | Health Check Path | `/api/v1/health` |
3. **Environment Variables** (pestaña Environment):
   | Variable | Valor | Notas |
   |---|---|---|
   | `ENVIRONMENT` | `production` | Activa validaciones extra (rechaza `SECRET_KEY` de ejemplo y `CORS_ORIGINS=*`). |
   | `DATABASE_URL` | la de Supabase del paso 1.3 | |
   | `SECRET_KEY` | secreto 1 | ≥ 32 caracteres. |
   | `CORS_ORIGINS` | `https://pyops.vercel.app` | El dominio **exacto** de tu frontend (lo sabrás en el paso 3; puedes volver a editarlo). Varios: separados por comas. |
   | `CORS_ORIGIN_REGEX` | *(opcional)* `https://pyops-[a-z0-9-]+-tu-usuario\.vercel\.app` | Solo si quieres que funcionen las *Preview Deployments* de Vercel. |
   | `TRUSTED_PROXY_HOPS` | `1` | Para que el límite de intentos y la auditoría usen la IP real del visitante (ver «Comprobaciones»). |
   | `CRON_SECRET` | secreto 2 | Activa `POST /api/v1/internal/run-due`. |
   | `DEMO_ACCOUNTS` | `ana.rojas@pyops.dev,javier.soto@pyops.dev` | Cuentas públicas que no pueden cambiar su contraseña ni su nombre. |
   | `ALLOW_PRIVATE_TARGETS` | `false` | **Nunca** `true` en un servidor público. |
   | `DOCS_ENABLED` | `true` o `false` | Swagger en `/docs`; útil para mostrar la API en el portafolio. |
   | `SCHEDULER_ENABLED` | `true` | Valor por defecto. |

   `PORT` **no** se define: Render lo inyecta y el Dockerfile lo usa (`${PORT:-8000}`).
4. **Create Web Service**. En los logs deberías ver `Running upgrade … -> e0f1a2b3c4d5` y luego `Uvicorn running on http://0.0.0.0:10000`.
5. Prueba: `https://<tu-servicio>.onrender.com/api/v1/health` → `{"status":"ok","database":"ok","environment":"production"}`.

## 3. Frontend en Vercel

1. https://vercel.com → **Add New… → Project** → importa el repo.
2. Configuración:
   | Campo | Valor |
   |---|---|
   | Root Directory | `frontend` |
   | Framework Preset | Vite (lo toma de `frontend/vercel.json`) |
   | Build Command / Output | `pnpm build` / `dist` (también en `vercel.json`) |
3. **Environment Variables**: `VITE_API_URL` = `https://<tu-servicio>.onrender.com` (**sin** `/api/v1` y sin barra final). Se incrusta al compilar: si la cambias, **vuelve a desplegar**.
4. **Deploy**. Copia el dominio de producción (p. ej. `https://pyops.vercel.app`) y ponlo en `CORS_ORIGINS` en Render (Render redespliega solo al guardar).

`frontend/vercel.json` ya incluye la regla que envía cualquier ruta a `index.html` (sin ella, recargar `/monitors` daría 404) y cabeceras de seguridad básicas.

## 4. Cargar los datos de demostración

Render Free no ofrece una consola en el servicio, así que los scripts se ejecutan **desde tu WSL** contra la base de Supabase, reutilizando la imagen de Docker Compose. El backend de Render debe haber arrancado al menos una vez (crea las tablas).

```bash
cd /mnt/c/Proyectos/PyOps
export PROD_DB='postgresql+psycopg://postgres.abcd1234:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:5432/postgres?sslmode=require'

# 1) Tu administrador, con una contraseña PRIVADA (se pide por teclado)
docker compose run --rm --no-deps -e DATABASE_URL="$PROD_DB" -e SCHEDULER_ENABLED=false \
  backend python -m app.scripts.create_admin --email admin@pyops.dev --name "Roque"

# 2) Los datos de demo. El admin ya existe → se reutiliza y conserva su contraseña privada.
#    El resto de cuentas usa esta contraseña PÚBLICA:
docker compose run --rm --no-deps -e DATABASE_URL="$PROD_DB" -e SCHEDULER_ENABLED=false \
  backend python -m app.scripts.seed_demo_data --password 'DemoPyOps2026'
```

El script solo escribe si la base está vacía; si algo falla a mitad, no deja datos a medias en usuarios, activos y monitores. Para tu README de portafolio, publica **solo** la cuenta de consulta (`ana.rojas@pyops.dev` / `DemoPyOps2026`), que está protegida por `DEMO_ACCOUNTS`. **No publiques** cuentas de técnico ni de administrador: los técnicos pueden crear monitores, y eso hace que el servidor haga peticiones a destinos elegidos por el visitante (están protegidas contra SSRF, pero no hay motivo para exponerlo).

Para tu entorno local con Docker es lo mismo, sin `-e DATABASE_URL`:
```bash
docker compose exec backend python -m app.scripts.seed_demo_data --password 'DemoPyOps2026'
```

## 5. El planificador y el plan gratuito de Render

**El problema:** Render apaga un servicio Free tras **15 minutos sin tráfico entrante** y lo vuelve a arrancar con la siguiente petición (tarda hasta ~1 minuto). Mientras duerme, el planificador interno (APScheduler) no corre: no hay comprobaciones, ni eventos, ni resúmenes. Las peticiones **salientes** del propio monitoreo no cuentan como tráfico.

**La solución implementada:** un endpoint que un cron externo llama con un secreto.

```
POST https://<tu-servicio>.onrender.com/api/v1/internal/run-due
Cabecera: X-Cron-Secret: <CRON_SECRET>
→ 200 {"claimed": 2}
```

- La petición **despierta** al servicio y ejecuta **una vez** el ciclo del planificador (todas las tareas vencidas, incluido el monitoreo) esperando a que termine.
- Sin `CRON_SECRET` el endpoint responde 404; con secreto incorrecto, 401. No aparece en Swagger.
- Es seguro aunque el planificador interno también esté activo: el reclamo en la BD (`SKIP LOCKED` + arrendamiento) impide ejecutar dos veces la misma tarea.

**Configurarlo en https://cron-job.org (gratis):**
1. *Create cronjob* → URL: `https://<tu-servicio>.onrender.com/api/v1/internal/run-due`.
2. Schedule: **cada 10 minutos**.
3. *Advanced* → Request method **POST**; Headers: `X-Cron-Secret: <CRON_SECRET>`; Timeout: 60–120 s (la primera llamada tras dormir incluye el arranque).
4. Guarda y usa *Test run*: debe responder 200 con `{"claimed": …}`.

Alternativa sin cuentas nuevas: un *workflow* de GitHub Actions con `on: schedule` (cada 10 min) que haga ese `curl`, guardando el secreto en *Repository secrets*. Funciona, pero GitHub suele retrasar las ejecuciones programadas varios minutos.

**Consecuencias, para que no te sorprendan:**
- Con un cron cada 10 min el servicio prácticamente no se duerme: consume ~720 h de las **750 h gratuitas mensuales por workspace**. Si tienes **otro** servicio Free en la misma cuenta, entre los dos se agotarán y Render suspenderá ambos hasta el mes siguiente.
- Render permite este patrón, pero ha dicho en su foro que mantener despiertos servicios Free de forma artificial no es el uso previsto. Aquí el cron hace trabajo real (el monitoreo), pero si la demo pasa a ser algo serio, la respuesta correcta es una instancia de pago (sin suspensión).
- Si prefieres **ahorrar horas**, pon el cron cada 30–60 min: la demo seguirá generando historial (más espaciado) y el primer visitante tras una pausa esperará el arranque en frío.
- Render puede reiniciar un servicio Free en cualquier momento; no pasa nada: el calendario vive en PostgreSQL.

## 6. Comprobaciones finales

- [ ] `GET /api/v1/health` responde `environment: production`.
- [ ] En el frontend de Vercel puedes entrar con la cuenta de demo y el Dashboard muestra datos.
- [ ] Recargar el navegador en `/monitors` no da 404 (reescritura de Vercel).
- [ ] La consola del navegador no muestra errores de CORS. Si los hay, revisa que `CORS_ORIGINS` sea **exactamente** el origen (`https://…vercel.app`, sin barra final).
- [ ] **IP real:** entra con tu admin, abre *Auditoría* y mira la IP del último «Inicio de sesión». Debe ser tu IP pública (compárala con https://ifconfig.me). Si ves una IP interna de Render (10.x, 172.16–31.x), sube `TRUSTED_PROXY_HOPS` a `2` y repite. **Nunca** uses `--forwarded-allow-ips='*'` en uvicorn: tomaría la primera IP de `X-Forwarded-For`, que el visitante puede inventar.
- [ ] `ana.rojas@pyops.dev` no puede cambiar su contraseña en «Mi perfil» (403).
- [ ] cron-job.org muestra ejecuciones con 200 y en *Automatizaciones* aparece la tarea de monitoreo ejecutándose.

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `connection to server … failed: Network is unreachable` en Render | Usaste la *Direct connection* de Supabase (IPv6). Cambia a *Session pooler*. |
| `SSL connection is required` / `no pg_hba.conf entry` | Falta `?sslmode=require` en `DATABASE_URL`. |
| `password authentication failed` | El usuario del pooler es `postgres.<ref>` (con el sufijo), no `postgres`; o la contraseña tiene caracteres sin codificar. |
| El backend no arranca: `SECRET_KEY de ejemplo…` / `CORS_ORIGINS='*'…` | Validaciones de `ENVIRONMENT=production`: usa un secreto real y un origen concreto. |
| El frontend llama a `https://<vercel>/api/v1/...` y recibe 404 | `VITE_API_URL` no estaba definida **al compilar**. Defínela y redespliega. |
| La primera carga tarda ~1 min | El servicio Render estaba dormido. Revisa que el cron esté activo. |
| El monitor «NAS de respaldos (red local)» aparece como «Desconocido» | Es intencional: apunta a una IP privada y la protección SSRF lo bloquea. Sirve para mostrar esa protección en la demo. |
