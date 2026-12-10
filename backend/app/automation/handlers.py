"""Operaciones que una tarea puede ejecutar. Son funciones fijas del código: ninguna acepta comandos, rutas, SQL ni
código del usuario; solo reciben números/booleanos ya validados contra su FieldSpec."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.automation.types import TaskResult
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Alert, AutomationRun, CheckResult, Event, Monitor


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------------------------- comprobación de monitores
async def run_checks(config: dict) -> TaskResult:
    from app.monitoring.runner import run_due_checks  # import tardío: evita ciclos

    executed = await run_due_checks()
    if executed == 0:
        return TaskResult("OK", "Sin comprobaciones pendientes", {"executed": 0}, idle=True)
    return TaskResult("OK", f"Ejecutó {executed} comprobación(es) de monitores", {"executed": executed})


# ---------------------------------------------------------------------------------------------------- limpieza controlada
def _purge(db: Session, model, condition, batch: int) -> int:
    """Borra como máximo `batch` filas (las más antiguas primero) para acotar el tiempo y el bloqueo de tablas."""
    ids = select(model.id).where(condition).order_by(model.id).limit(batch)
    deleted = db.execute(delete(model).where(model.id.in_(ids))).rowcount or 0
    db.commit()
    return deleted


def _cleanup(config: dict, batch: int) -> TaskResult:
    now = _now()
    checks_cut = now - timedelta(days=config["check_results_days"])
    events_cut = now - timedelta(days=config["events_days"])
    runs_cut = now - timedelta(days=config["runs_days"])
    with SessionLocal() as db:
        counts = {
            "check_results": _purge(db, CheckResult, CheckResult.checked_at < checks_cut, batch),
            "events": _purge(db, Event, Event.created_at < events_cut, batch),
            # Las alertas SIN LEER nunca se borran; la auditoría (audit_logs) tampoco se toca jamás.
            "read_alerts": _purge(db, Alert, (Alert.is_read.is_(True)) & (Alert.created_at < events_cut), batch),
            "runs": _purge(db, AutomationRun, AutomationRun.started_at < runs_cut, batch),
        }
    more = any(n >= batch for n in counts.values())
    msg = (
        f"Eliminados: {counts['check_results']} resultados de comprobación, {counts['events']} eventos, "
        f"{counts['read_alerts']} alertas leídas, {counts['runs']} ejecuciones de tareas"
    )
    if more:
        msg += " (límite por ejecución alcanzado: continuará en la próxima)"
    return TaskResult("OK", msg, {**counts, "batch_limit": batch, "more_pending": more})


async def cleanup_old_results(config: dict) -> TaskResult:
    return await asyncio.to_thread(_cleanup, config, get_settings().cleanup_batch_size)


# ------------------------------------------------------------------------------------------ resumen de disponibilidad
def _summary(config: dict) -> TaskResult:
    hours = config["window_hours"]
    since = _now() - timedelta(hours=hours)
    with SessionLocal() as db:
        monitors = db.scalars(select(Monitor).where(Monitor.is_archived.is_(False)).order_by(Monitor.name)).all()
        known = CheckResult.status != "UNKNOWN"
        rows = {
            r.monitor_id: (r.known, r.up)
            for r in db.execute(
                select(
                    CheckResult.monitor_id,
                    func.count().filter(known).label("known"),
                    func.count().filter(CheckResult.status.in_(("ONLINE", "WARNING"))).label("up"),
                ).where(CheckResult.checked_at >= since).group_by(CheckResult.monitor_id)
            )
        }
        per_monitor, total_known, total_up = [], 0, 0
        for m in monitors:
            k, u = rows.get(m.id, (0, 0))
            total_known += k
            total_up += u
            per_monitor.append({
                "id": m.id, "name": m.name, "checks": k, "availability_percent": round(u * 100 / k, 2) if k else None,
            })
        with_data = [m for m in per_monitor if m["checks"]]
        if not monitors:
            return TaskResult("OK", "No hay monitores para resumir", {"window_hours": hours, "monitors": []})
        if not with_data:
            return TaskResult("OK", f"Sin comprobaciones en las últimas {hours} h", {"window_hours": hours, "monitors": per_monitor})

        overall = round(total_up * 100 / total_known, 2)
        below = sorted((m for m in with_data if m["availability_percent"] < 99), key=lambda m: m["availability_percent"])
        message = (
            f"Disponibilidad global {overall:g} % en las últimas {hours} h "
            f"({len(with_data)} monitor(es) con datos, {len(below)} por debajo de 99 %)"
        )
        alert_id = None
        if config["create_alert"]:
            lines = [message + "."] + [f"· {m['name']}: {m['availability_percent']:g} %" for m in below[:5]]
            if len(below) > 5:
                lines.append(f"· … y {len(below) - 5} más")
            alert = Alert(severity="INFO", title=f"Resumen de disponibilidad ({hours} h)", description="\n".join(lines))
            db.add(alert)
            db.commit()
            alert_id = alert.id
    details = {
        "window_hours": hours, "overall_percent": overall, "monitors_with_data": len(with_data),
        "below_99": len(below), "alert_id": alert_id, "monitors": per_monitor[:100],
    }
    return TaskResult("OK", message, details)


async def availability_summary(config: dict) -> TaskResult:
    return await asyncio.to_thread(_summary, config)
