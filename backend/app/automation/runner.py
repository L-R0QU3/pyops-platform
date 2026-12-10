"""Ejecución de tareas: la programada (tick del planificador) y la manual comparten `execute_task`."""

import asyncio
import logging
import time
from datetime import datetime, timezone

from app.automation.registry import TASK_TYPES, TaskResult, validate_config
from app.automation.runtime import running_tasks
from app.core.config import get_settings
from app.core.errors import UnprocessableError
from app.services import automations as service

logger = logging.getLogger("pyops.automation")
_inflight: set[asyncio.Task] = set()


async def execute_task(task_id: int, *, trigger: str, user_id: int | None) -> service.RunRecord | None:
    """Ejecuta UNA tarea con límite de tiempo. No lanza excepciones del manejador: las convierte en un resultado ERROR."""
    info = await asyncio.to_thread(service.load_task_for_run, task_id)
    if info is None:
        return None
    spec = TASK_TYPES[info.task_type]
    started_at = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    try:
        config = validate_config(spec, info.config)  # se revalida siempre: la config guardada podría estar desfasada
        async with asyncio.timeout(spec.timeout_seconds):
            result = await spec.handler(config)
    except UnprocessableError as exc:
        result = TaskResult("ERROR", f"Configuración inválida: {exc.detail}")
    except TimeoutError:
        result = TaskResult("ERROR", f"La tarea superó el tiempo máximo ({spec.timeout_seconds} s)")
    except Exception:  # noqa: BLE001 - nunca filtrar detalles internos al historial
        logger.exception("Fallo inesperado en la tarea %s", info.name)
        result = TaskResult("ERROR", "Error interno al ejecutar la tarea")
    finished_at = datetime.now(timezone.utc)
    duration_ms = (time.perf_counter() - t0) * 1000
    return await asyncio.to_thread(service.finish_run, info, trigger, user_id, result, started_at, finished_at, duration_ms)


async def _run_scheduled(task_id: int) -> None:
    try:
        await execute_task(task_id, trigger="schedule", user_id=None)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo registrar la ejecución de la tarea %s", task_id)
    finally:
        running_tasks.end(task_id)


async def run_due_automations(*, wait: bool = False) -> int:
    """Un tick: reclama las tareas vencidas y las lanza EN SEGUNDO PLANO (una tarea larga no bloquea al planificador).

    `wait=True` espera a que terminen (pruebas)."""
    ids = await asyncio.to_thread(service.claim_due_tasks, get_settings().max_automation_tasks)
    spawned: list[asyncio.Task] = []
    for task_id in ids:
        if not running_tasks.begin(task_id):  # ya corre en este proceso (p. ej. ejecución manual)
            continue
        task = asyncio.create_task(_run_scheduled(task_id))
        _inflight.add(task)
        task.add_done_callback(_inflight.discard)
        # Se libera SIEMPRE al terminar la tarea asyncio, incluso si se cancela antes de empezar (el finally no correría).
        task.add_done_callback(lambda _t, tid=task_id: running_tasks.end(tid))
        spawned.append(task)
    if wait and spawned:
        await asyncio.gather(*spawned)
    return len(ids)


async def safe_tick() -> None:
    try:
        await run_due_automations()
    except Exception:  # noqa: BLE001
        logger.exception("Error en el ciclo del planificador de automatizaciones")


async def shutdown() -> None:
    """Al apagar la API: cancela lo que siga en curso."""
    for task in list(_inflight):
        task.cancel()
    if _inflight:
        await asyncio.gather(*list(_inflight), return_exceptions=True)
