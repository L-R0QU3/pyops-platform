# Arquitectura
Dos aplicaciones: `backend/` (FastAPI, por capas: api → services → repositories → models; `monitoring/` motor de comprobaciones; `automation/` y `tasks/` tareas programadas) y `frontend/` (React SPA que habla con `/api/v1` mediante proxy de Vite).
Estado actual: solo existen `core/config.py`, `db/`, `models/`, `main.py` (health). El resto de carpetas están vacías a propósito, listas para las siguientes fases.
Flujo: Navegador → Vite (proxy /api) → FastAPI → SQLAlchemy → PostgreSQL.
