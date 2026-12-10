"""Ejecución en segundo plano de las comprobaciones vencidas (un "tick" del planificador)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.core.config import get_settings
from app.monitoring.engine import CheckOutcome, MonitorSpec, perform_check
from app.monitoring.registry import running
from app.services import monitors as service

logger = logging.getLogger("pyops.monitoring")

Checker = Callable[[MonitorSpec], Awaitable[CheckOutcome]]


async def run_due_checks(*, checker: Checker = perform_check, batch: int | None = None, concurrency: int | None = None) -> int:
    """Reclama los monitores vencidos y los comprueba con concurrencia acotada. Devuelve cuántos ejecutó."""
    settings = get_settings()
    claimed = await asyncio.to_thread(service.claim_due, batch or settings.monitor_batch_size)
    if not claimed:
        return 0
    sem = asyncio.Semaphore(concurrency or settings.monitor_max_concurrency)

    async def one(monitor_id: int, spec: MonitorSpec) -> None:
        if not running.begin(monitor_id):  # ya hay una comprobación manual en este proceso
            return
        try:
            async with sem:
                try:
                    outcome = await checker(spec)
                except Exception:  # noqa: BLE001
                    logger.exception("Fallo inesperado del comprobador (monitor %s)", monitor_id)
                    outcome = CheckOutcome("UNKNOWN", error_message="Error interno al ejecutar la comprobación")
                await asyncio.to_thread(service.record_result, monitor_id, outcome)
        except Exception:  # noqa: BLE001 - un monitor con problemas no debe afectar a los demás
            logger.exception("No se pudo registrar el resultado del monitor %s", monitor_id)
        finally:
            running.end(monitor_id)

    await asyncio.gather(*(one(mid, spec) for mid, spec in claimed))
    return len(claimed)
