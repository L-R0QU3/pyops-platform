from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.automation.registry import (
    DEFAULT_TASKS, TASK_TYPES, TaskResult, TaskType, default_config, validate_config, validate_frequency,
)
from app.automation.runtime import running_tasks
from app.core.config import get_settings
from app.core.errors import ConflictError, DomainError, NotFoundError, TooManyRequestsError, UnprocessableError
from app.core.ratelimit import RateLimiter
from app.db.session import SessionLocal
from app.models import AutomationRun, AutomationTask, User
from app.schemas.automation import (
    AutomationCreate, AutomationOut, AutomationRunOut, AutomationTypeOut, AutomationUpdate, FieldOut,
)
from app.services.audit import log_action

LEASE_MARGIN_SECONDS = 60  # sobre el timeout del tipo, antes de que otro proceso pueda reclamar la tarea
manual_run_limiter = RateLimiter(get_settings().automation_run_rate_per_minute, 60.0)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _spec(task_type: str) -> TaskType:
    return TASK_TYPES[task_type]


# ----------------------------------------------------------------------------------------------------------- presentación
def to_out(task: AutomationTask) -> AutomationOut:
    spec = _spec(task.task_type)
    return AutomationOut(
        id=task.id, name=task.name, description=task.description, task_type=task.task_type, task_type_label=spec.label,
        frequency_seconds=task.frequency_seconds, frequency_min=spec.min_frequency, frequency_max=spec.max_frequency,
        is_enabled=task.is_enabled, is_running=running_tasks.is_running(task.id), last_run_at=task.last_run_at,
        next_run_at=task.next_run_at, last_result=task.last_result, last_message=task.last_message,
        config=task.config or {}, can_delete=not spec.singleton, created_at=task.created_at, updated_at=task.updated_at,
    )


def type_catalog() -> list[AutomationTypeOut]:
    return [
        AutomationTypeOut(
            task_type=s.key, label=s.label, description=s.description, singleton=s.singleton,
            default_frequency=s.default_frequency, min_frequency=s.min_frequency, max_frequency=s.max_frequency,
            fields=[FieldOut(key=f.key, label=f.label, kind=f.kind, default=f.default, min=f.min, max=f.max, help=f.help) for f in s.fields],
            default_config=default_config(s),
        )
        for s in TASK_TYPES.values()
    ]


def run_out(run: AutomationRun, user_name: str | None) -> AutomationRunOut:
    return AutomationRunOut(
        id=run.id, task_id=run.task_id, task_name=run.task_name, task_type=run.task_type, trigger=run.trigger,
        triggered_by=run.triggered_by, triggered_by_name=user_name, status=run.status, message=run.message,
        details=run.details, started_at=run.started_at, finished_at=run.finished_at, duration_ms=run.duration_ms,
    )


# ------------------------------------------------------------------------------------------------------------------ CRUD
def ensure_default_tasks(db: Session) -> int:
    """Crea las tareas predefinidas que falten (idempotente). Se ejecuta al arrancar la API."""
    created = 0
    now = utcnow()
    for d in DEFAULT_TASKS:
        spec = _spec(d["task_type"])
        exists = (
            db.scalar(select(AutomationTask.id).where(AutomationTask.task_type == spec.key))
            if spec.singleton
            else db.scalar(select(AutomationTask.id).where(AutomationTask.name == d["name"]))
        )
        if exists:
            continue
        delay = timedelta(seconds=spec.default_frequency) if d["first_run_delay"] else timedelta(0)
        db.add(AutomationTask(
            name=d["name"], description=d["description"], task_type=spec.key, frequency_seconds=spec.default_frequency,
            is_enabled=d["is_enabled"], next_run_at=now + delay, config=default_config(spec),
        ))
        created += 1
    db.commit()
    return created


def ensure_default_tasks_standalone() -> int:
    with SessionLocal() as db:
        return ensure_default_tasks(db)


def get_or_404(db: Session, task_id: int) -> AutomationTask:
    task = db.get(AutomationTask, task_id)
    if task is None:
        raise NotFoundError("Tarea no encontrada")
    return task


def list_tasks(db: Session) -> list[AutomationTask]:
    return list(db.scalars(select(AutomationTask).order_by(AutomationTask.id)))


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    q = select(AutomationTask.id).where(func.lower(AutomationTask.name) == name.lower())
    if exclude_id is not None:
        q = q.where(AutomationTask.id != exclude_id)
    return db.scalar(q) is not None


def _flush(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Ya existe una tarea con ese nombre") from None


def create_task(db: Session, data: AutomationCreate, actor: User) -> AutomationTask:
    spec = TASK_TYPES.get(data.task_type)
    if spec is None:
        raise UnprocessableError(f"Tipo de tarea no permitido. Disponibles: {', '.join(TASK_TYPES)}")
    if spec.singleton:
        raise UnprocessableError(f"«{spec.label}» es una tarea del sistema y ya existe: edítala en lugar de crear otra")
    total = db.scalar(select(func.count()).select_from(AutomationTask)) or 0
    if total >= get_settings().max_automation_tasks:
        raise DomainError(f"Se alcanzó el máximo de tareas ({get_settings().max_automation_tasks})")
    if _name_taken(db, data.name):
        raise ConflictError("Ya existe una tarea con ese nombre")
    frequency = validate_frequency(spec, data.frequency_seconds or spec.default_frequency)
    config = validate_config(spec, data.config)
    task = AutomationTask(
        name=data.name, description=data.description, task_type=spec.key, frequency_seconds=frequency,
        is_enabled=data.is_enabled, config=config,
        next_run_at=utcnow() + timedelta(seconds=frequency) if data.is_enabled else None,  # primera ejecución tras un período
    )
    db.add(task)
    _flush(db)
    log_action(db, "automation_created", actor.id, "automation", task.id, {
        "name": task.name, "task_type": task.task_type, "frequency_seconds": frequency, "config": config, "is_enabled": task.is_enabled,
    })
    db.commit()
    return task


def update_task(db: Session, task: AutomationTask, data: AutomationUpdate, actor: User) -> AutomationTask:
    spec = _spec(task.task_type)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and _name_taken(db, changes["name"], exclude_id=task.id):
        raise ConflictError("Ya existe una tarea con ese nombre")
    if "frequency_seconds" in changes:
        validate_frequency(spec, changes["frequency_seconds"])
    if "config" in changes:
        changes["config"] = validate_config(spec, {**(task.config or {}), **changes["config"]})  # fusión parcial + validación

    diff = {}
    for field, new in changes.items():
        old = getattr(task, field)
        if old != new:
            diff[field] = {"from": old, "to": new}
            setattr(task, field, new)
    if not diff:
        return task

    now = utcnow()
    enabling = "is_enabled" in diff and task.is_enabled
    if not task.is_enabled:
        task.next_run_at = None
    elif enabling:
        # Las tareas con efectos (limpieza, resumen) esperan un período; el latido de monitoreo arranca ya.
        task.next_run_at = now + (timedelta(seconds=task.frequency_seconds) if spec.records_scheduled_runs else timedelta(0))
    elif "frequency_seconds" in diff:
        task.next_run_at = max(now, (task.last_run_at or now) + timedelta(seconds=task.frequency_seconds))
    _flush(db)
    log_action(db, "automation_updated", actor.id, "automation", task.id, {"name": task.name, "changes": diff})
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, task: AutomationTask, actor: User) -> None:
    spec = _spec(task.task_type)
    if spec.singleton:
        raise ConflictError("Es una tarea del sistema y no se puede eliminar; puedes deshabilitarla")
    log_action(db, "automation_deleted", actor.id, "automation", task.id, {"name": task.name, "task_type": task.task_type})
    db.delete(task)  # el historial de ejecuciones se conserva (task_id pasa a NULL; guarda nombre y tipo)
    db.commit()


# ----------------------------------------------------------------------------------------------------------- ejecución
def claim_due_tasks(limit: int) -> list[int]:
    """Reclama las tareas vencidas de forma atómica (SKIP LOCKED) y les pone un arrendamiento = timeout del tipo + margen."""
    now = utcnow()
    with SessionLocal() as db:
        rows = db.execute(
            select(AutomationTask.id, AutomationTask.task_type)
            .where(AutomationTask.is_enabled.is_(True), (AutomationTask.next_run_at.is_(None)) | (AutomationTask.next_run_at <= now))
            .order_by(AutomationTask.next_run_at.nulls_first(), AutomationTask.id)
            .limit(limit).with_for_update(skip_locked=True)
        ).all()
        for task_id, task_type in rows:
            lease = timedelta(seconds=_spec(task_type).timeout_seconds + LEASE_MARGIN_SECONDS)
            db.execute(update(AutomationTask).where(AutomationTask.id == task_id).values(next_run_at=now + lease))
        db.commit()
    return [r[0] for r in rows]


def prepare_manual_run(task_id: int, user_id: int) -> None:
    """Valida y reserva una ejecución manual: 404 / 429 (límite por usuario) / 409 (ya en ejecución)."""
    with SessionLocal() as db:
        get_or_404(db, task_id)
    if not manual_run_limiter.allow(user_id):
        raise TooManyRequestsError("Demasiadas ejecuciones manuales. Espera un minuto")
    if not running_tasks.begin(task_id):
        raise ConflictError("La tarea ya se está ejecutando")


@dataclass(frozen=True)
class TaskRunInfo:
    id: int
    name: str
    task_type: str
    config: dict
    frequency_seconds: int


def load_task_for_run(task_id: int) -> TaskRunInfo | None:
    with SessionLocal() as db:
        t = db.get(AutomationTask, task_id)
        return None if t is None else TaskRunInfo(t.id, t.name, t.task_type, dict(t.config or {}), t.frequency_seconds)


@dataclass(frozen=True)
class RunRecord:
    run_id: int | None
    status: str
    message: str


def finish_run(
    info: TaskRunInfo, trigger: str, user_id: int | None, result: TaskResult,
    started_at: datetime, finished_at: datetime, duration_ms: float,
) -> RunRecord:
    """Reprograma la tarea y, si corresponde, guarda la ejecución en el historial y la audita."""
    spec = _spec(info.task_type)
    record = trigger == "manual" or spec.records_scheduled_runs
    with SessionLocal() as db:
        task = db.scalar(select(AutomationTask).where(AutomationTask.id == info.id).with_for_update())
        if task is not None:
            task.last_run_at = finished_at
            task.next_run_at = finished_at + timedelta(seconds=task.frequency_seconds) if task.is_enabled else None
            if not (result.idle and trigger == "schedule"):  # un latido sin trabajo no pisa el último resultado real
                task.last_result, task.last_message = result.status, result.message
        run_id = None
        if record:
            run = AutomationRun(
                task_id=task.id if task is not None else None, task_name=info.name, task_type=info.task_type, trigger=trigger,
                triggered_by=user_id, status=result.status, message=result.message, details=result.details,
                started_at=started_at, finished_at=finished_at, duration_ms=duration_ms,
            )
            db.add(run)
            db.flush()
            run_id = run.id
            log_action(db, "automation_run", user_id, "automation", info.id, {
                "task": info.name, "trigger": trigger, "status": result.status, "run_id": run_id,
            })
        db.commit()
    return RunRecord(run_id, result.status, result.message)


def list_runs(db: Session, *, task_id: int | None, status: str | None, trigger: str | None, page: int, page_size: int):
    from app.models import User as U

    cond = []
    if task_id is not None:
        cond.append(AutomationRun.task_id == task_id)
    if status:
        cond.append(AutomationRun.status == status)
    if trigger:
        cond.append(AutomationRun.trigger == trigger)
    total = db.scalar(select(func.count()).select_from(AutomationRun).where(*cond)) or 0
    rows = db.execute(
        select(AutomationRun, U.full_name).outerjoin(U, AutomationRun.triggered_by == U.id).where(*cond)
        .order_by(AutomationRun.started_at.desc(), AutomationRun.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return rows, total


def get_run_response(run_id: int, task_id: int):
    from app.schemas.automation import RunNowResponse

    with SessionLocal() as db:
        row = db.execute(
            select(AutomationRun, User.full_name).outerjoin(User, AutomationRun.triggered_by == User.id).where(AutomationRun.id == run_id)
        ).first()
        task = db.get(AutomationTask, task_id)
        if row is None:
            raise NotFoundError("Ejecución no encontrada")
        if task is None:  # la tarea se eliminó durante la ejecución manual
            raise NotFoundError("Tarea no encontrada")
        return RunNowResponse(task=to_out(task), run=run_out(*row))
