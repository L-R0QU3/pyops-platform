import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import DomainError
from app.db.session import engine

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Al arrancar: garantiza las tareas predefinidas y, si SCHEDULER_ENABLED=true, inicia el planificador."""
    from app.automation import runner as automation_runner
    from app.services.automations import ensure_default_tasks_standalone

    try:
        await asyncio.to_thread(ensure_default_tasks_standalone)
    except Exception:  # noqa: BLE001 - no impedir el arranque si la BD aún no está lista
        logging.getLogger("pyops").exception("No se pudieron verificar las tareas predefinidas")
    scheduler = None
    if settings.scheduler_enabled:
        from app.monitoring.scheduler import create_scheduler

        scheduler = create_scheduler(settings)
        scheduler.start()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)
    await automation_runner.shutdown()


app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url=None,
    openapi_url="/api/v1/openapi.json" if settings.docs_enabled else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


app.include_router(api_router)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    """Manejo centralizado de errores de negocio: siempre {"detail": "..."}."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/api/v1/health", tags=["system"])
def health() -> dict:
    """Healthcheck: comprueba que la API responde y que PostgreSQL es alcanzable."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok", "environment": settings.environment}
