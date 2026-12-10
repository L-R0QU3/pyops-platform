from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.automation.runner import safe_tick
from app.core.config import Settings


def create_scheduler(settings: Settings) -> AsyncIOScheduler:
    """Un único trabajo periódico que busca TAREAS DE AUTOMATIZACIÓN vencidas (incluida la comprobación de monitores).

    El calendario real (next_run_at) vive en PostgreSQL, por eso sobrevive a reinicios sin jobstore de APScheduler.
    max_instances=1 + coalesce evitan ciclos solapados; el reclamo SKIP LOCKED evita duplicados entre procesos.
    """
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        safe_tick, "interval", seconds=settings.automation_tick_seconds, id="run_automations",
        max_instances=1, coalesce=True, misfire_grace_time=30,
    )
    return scheduler
