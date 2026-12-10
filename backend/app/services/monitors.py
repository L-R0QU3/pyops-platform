from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, DomainError, NotFoundError, TooManyRequestsError, UnprocessableError
from app.core.ratelimit import RateLimiter
from app.db.session import SessionLocal
from app.models import Alert, Asset, CheckResult, Event, Monitor, User
from app.monitoring import resolver
from app.monitoring.engine import CheckOutcome, MonitorSpec, policy_from_settings
from app.monitoring.policy import NormalizedTarget, TargetNotAllowed, parse_target, redact_url, validate_resolved
from app.monitoring.registry import running
from app.monitoring.transitions import classify_transition
from app.repositories import monitors as repo
from app.schemas.monitor import MonitorCreate, MonitorOut, MonitorUpdate
from app.services.audit import log_action

LEASE_SECONDS = 30  # margen sobre el timeout antes de que otro worker pueda reclamar un monitor "en curso"
manual_check_limiter = RateLimiter(get_settings().manual_check_rate_per_minute, 60.0)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_out(monitor: Monitor, user: User | None = None) -> MonitorOut:
    out = MonitorOut.model_validate(monitor)
    out.asset_name = monitor.asset.name if monitor.asset else None
    if user is not None and user.role.name == "viewer":
        out.target = redact_url(out.target)  # la query puede llevar tokens: no se muestra a usuarios de solo lectura
    return out


def get_or_404(db: Session, monitor_id: int) -> Monitor:
    monitor = repo.get_by_id(db, monitor_id)
    if monitor is None:
        raise NotFoundError("Monitor no encontrado")
    return monitor


# --------------------------------------------------------------------------------------------- validación de destino
def validate_target(check_type: str, target: str, port: int | None) -> NormalizedTarget:
    policy = policy_from_settings()
    try:
        nt = parse_target(check_type, target, port, policy)
        if nt.ip is None:
            # Si el nombre resuelve AHORA a una dirección prohibida se rechaza. Si no resuelve se acepta:
            # un servicio caído debe poder monitorearse. La comprobación vuelve a validar en cada ejecución.
            try:
                ips = resolver.resolve_sync(nt.host)
            except resolver.ResolutionError:
                ips = []
            if ips:
                validate_resolved(nt.host, ips, policy)
    except TargetNotAllowed as exc:
        raise UnprocessableError(str(exc)) from None
    return nt


def _check_asset(db: Session, asset_id: int | None) -> None:
    if asset_id is None:
        return
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise UnprocessableError("El activo indicado no existe")
    if asset.is_archived:
        raise UnprocessableError("El activo indicado está archivado")


def _audit_value(field: str, value):
    return redact_url(value) if field == "target" and isinstance(value, str) else value


# --------------------------------------------------------------------------------------------------------------- CRUD
def create_monitor(db: Session, data: MonitorCreate, actor: User) -> Monitor:
    settings = get_settings()
    total = db.scalar(select(func.count()).select_from(Monitor).where(Monitor.is_archived.is_(False))) or 0
    if total >= settings.max_monitors:
        raise DomainError(f"Se alcanzó el máximo de monitores ({settings.max_monitors})")
    _check_asset(db, data.asset_id)
    nt = validate_target(data.check_type, data.target, data.port)
    monitor = Monitor(
        name=data.name, check_type=data.check_type, target=nt.normalized, port=nt.port if data.check_type == "tcp" else None,
        interval_seconds=data.interval_seconds, timeout_seconds=data.timeout_seconds,
        warning_threshold_ms=data.warning_threshold_ms, is_enabled=data.is_enabled, asset_id=data.asset_id,
        created_by=actor.id, current_status="UNKNOWN", next_check_at=utcnow() if data.is_enabled else None,
    )
    db.add(monitor)
    db.flush()
    log_action(db, "monitor_created", actor.id, "monitor", monitor.id, {
        "name": monitor.name, "check_type": monitor.check_type, "target": redact_url(monitor.target), "is_enabled": monitor.is_enabled,
    })
    db.commit()
    return repo.get_by_id(db, monitor.id)


def update_monitor(db: Session, monitor: Monitor, data: MonitorUpdate, actor: User) -> Monitor:
    if monitor.is_archived:
        raise ConflictError("El monitor está archivado: restáuralo para poder editarlo")
    changes = data.model_dump(exclude_unset=True)
    merged = {f: changes.get(f, getattr(monitor, f)) for f in (
        "check_type", "target", "port", "interval_seconds", "timeout_seconds", "warning_threshold_ms", "is_enabled", "asset_id")}

    if merged["timeout_seconds"] > merged["interval_seconds"]:
        raise UnprocessableError("El tiempo de espera no puede ser mayor que el intervalo")
    warn = merged["warning_threshold_ms"]
    if warn is not None and warn >= merged["timeout_seconds"] * 1000:
        raise UnprocessableError("El umbral de advertencia debe ser menor que el tiempo de espera")

    target_changed = any(f in changes and changes[f] != getattr(monitor, f) for f in ("check_type", "target", "port"))
    if target_changed:
        nt = validate_target(merged["check_type"], merged["target"], merged["port"])
        changes["target"] = nt.normalized
        changes["port"] = nt.port if merged["check_type"] == "tcp" else None
    if "asset_id" in changes and changes["asset_id"] != monitor.asset_id:
        _check_asset(db, changes["asset_id"])
    enabling = changes.get("is_enabled") is True and not monitor.is_enabled
    if enabling and monitor.asset_id is not None and monitor.asset is not None and monitor.asset.is_archived:
        raise ConflictError("El activo asociado está archivado: restáuralo antes de reactivar el monitor")

    diff = {}
    for field, new in changes.items():
        old = getattr(monitor, field)
        if old != new:
            diff[field] = {"from": _audit_value(field, old), "to": _audit_value(field, new)}
            setattr(monitor, field, new)
    if not diff:
        return monitor

    now = utcnow()
    if target_changed:  # el estado anterior ya no describe este destino
        monitor.current_status, monitor.last_checked_at = "UNKNOWN", None
    if not monitor.is_enabled:
        monitor.next_check_at = None
    elif enabling or target_changed or monitor.next_check_at is None:
        monitor.next_check_at = now
    elif "interval_seconds" in diff and monitor.last_checked_at:
        monitor.next_check_at = max(now, monitor.last_checked_at + timedelta(seconds=monitor.interval_seconds))
    log_action(db, "monitor_updated", actor.id, "monitor", monitor.id, {"changes": diff})
    db.commit()
    return repo.get_by_id(db, monitor.id)


def archive_monitor(db: Session, monitor: Monitor, actor: User) -> Monitor:
    if not monitor.is_archived:
        monitor.is_archived, monitor.is_enabled, monitor.next_check_at = True, False, None
        log_action(db, "monitor_archived", actor.id, "monitor", monitor.id, {"name": monitor.name})
        db.commit()
    return repo.get_by_id(db, monitor.id)


def restore_monitor(db: Session, monitor: Monitor, actor: User) -> Monitor:
    """Se restaura PAUSADO: el usuario decide cuándo reactivarlo."""
    if monitor.is_archived:
        monitor.is_archived = False
        log_action(db, "monitor_restored", actor.id, "monitor", monitor.id, {"name": monitor.name, "remains_paused": True})
        db.commit()
    return repo.get_by_id(db, monitor.id)


def pause_for_asset(db: Session, asset_id: int, actor_id: int) -> int:
    """Al archivar un activo se pausan sus monitores activos. Se llama dentro de la transacción del archivado."""
    monitors = db.scalars(
        select(Monitor).where(Monitor.asset_id == asset_id, Monitor.is_archived.is_(False), Monitor.is_enabled.is_(True))
    ).all()
    for m in monitors:
        m.is_enabled, m.next_check_at = False, None
        log_action(db, "monitor_paused", actor_id, "monitor", m.id, {"reason": "asset_archived", "asset_id": asset_id})
    return len(monitors)


# ------------------------------------------------------------------------------------------- historial y estadísticas
def get_stats(db: Session, monitor_id: int, hours: int = 24) -> dict:
    checks, known, up, avg = repo.stats(db, monitor_id, utcnow() - timedelta(hours=hours))
    return {
        "window_hours": hours, "checks": checks,
        "availability_percent": round(up * 100 / known, 2) if known else None,
        "avg_response_ms": round(avg, 1) if avg is not None else None,
    }


# ------------------------------------------------------------------------------------- ejecución de comprobaciones
@dataclass(frozen=True)
class RecordedCheck:
    monitor_id: int
    result_id: int
    previous_status: str
    new_status: str
    event_id: int | None = None  # solo si hubo una transición de estado
    alert_id: int | None = None


def _spec(row) -> MonitorSpec:
    return MonitorSpec(row.check_type, row.target, row.port, row.timeout_seconds, row.warning_threshold_ms)


def claim_due(limit: int) -> list[tuple[int, MonitorSpec]]:
    """Reclama de forma atómica los monitores vencidos (FOR UPDATE SKIP LOCKED + arrendamiento en next_check_at).

    Seguro con varios workers/procesos: un monitor reclamado no vuelve a aparecer hasta que termina su comprobación
    (record_result reprograma) o vence el arrendamiento (timeout + 30 s), p. ej. si el proceso murió a mitad.
    """
    with SessionLocal() as db:
        rows = db.execute(
            text(
                """
                UPDATE monitors SET next_check_at = now() + make_interval(secs => (timeout_seconds + :lease)::double precision)
                WHERE id IN (
                    SELECT id FROM monitors
                    WHERE is_enabled AND NOT is_archived AND (next_check_at IS NULL OR next_check_at <= now())
                    ORDER BY next_check_at NULLS FIRST, id
                    LIMIT :n FOR UPDATE SKIP LOCKED)
                RETURNING id, check_type, target, port, timeout_seconds, warning_threshold_ms
                """
            ),
            {"lease": LEASE_SECONDS, "n": limit},
        ).all()
        db.commit()
    return [(r.id, _spec(r)) for r in rows]


def prepare_manual_check(monitor_id: int, user_id: int) -> MonitorSpec:
    """Valida y reserva una comprobación manual. Lanza 404/409/429 según corresponda."""
    settings = get_settings()
    with SessionLocal() as db:
        monitor = db.get(Monitor, monitor_id)
        if monitor is None:
            raise NotFoundError("Monitor no encontrado")
        if monitor.is_archived:
            raise ConflictError("El monitor está archivado")
        cooldown = settings.manual_check_cooldown_seconds
        if monitor.last_checked_at and (utcnow() - monitor.last_checked_at).total_seconds() < cooldown:
            raise TooManyRequestsError(f"Este monitor se comprobó hace menos de {cooldown} s. Espera un momento")
        if not manual_check_limiter.allow(user_id):
            raise TooManyRequestsError("Demasiadas comprobaciones manuales. Espera un minuto")
        if not running.begin(monitor_id):
            raise ConflictError("Ya hay una comprobación en curso para este monitor")
        # Arrendamiento: el planificador no lo tomará mientras dure la comprobación manual.
        monitor.next_check_at = utcnow() + timedelta(seconds=monitor.timeout_seconds + LEASE_SECONDS)
        db.commit()
        return MonitorSpec(monitor.check_type, monitor.target, monitor.port, monitor.timeout_seconds, monitor.warning_threshold_ms)


def record_result(monitor_id: int, outcome: CheckOutcome) -> RecordedCheck | None:
    """Guarda el resultado, actualiza el estado, reprograma y, SI EL ESTADO CAMBIÓ, genera evento + alerta.

    Todo ocurre en una sola transacción con el monitor bloqueado (FOR UPDATE): dos comprobaciones simultáneas del mismo
    monitor se serializan y la segunda ya ve el estado nuevo, así que nunca se duplica un evento.
    """
    with SessionLocal() as db:
        monitor = db.scalar(select(Monitor).where(Monitor.id == monitor_id).with_for_update())
        if monitor is None:
            return None
        previous = monitor.current_status
        had_previous_check = monitor.last_checked_at is not None
        result = CheckResult(
            monitor_id=monitor_id, status=outcome.status, http_status=outcome.http_status,
            response_time_ms=outcome.response_time_ms, duration_ms=outcome.duration_ms,
            error_message=outcome.error_message, details=outcome.details, checked_at=outcome.checked_at,
        )
        db.add(result)
        monitor.current_status = outcome.status
        monitor.last_checked_at = outcome.checked_at
        monitor.next_check_at = (
            utcnow() + timedelta(seconds=monitor.interval_seconds) if monitor.is_enabled and not monitor.is_archived else None
        )
        db.flush()

        event_id = alert_id = None
        transition = classify_transition(previous, outcome.status, had_previous_check, monitor.name, outcome.error_message)
        if transition is not None:
            event = Event(
                monitor_id=monitor_id, event_type=transition.event_type, previous_status=previous,
                new_status=outcome.status, message=transition.message,
            )
            db.add(event)
            db.flush()
            alert = Alert(
                monitor_id=monitor_id, event_id=event.id, severity=transition.severity,
                title=transition.title, description=transition.message,
            )
            db.add(alert)
            db.flush()
            event_id, alert_id = event.id, alert.id
            log_action(db, "monitor_status_changed", None, "monitor", monitor_id, {
                "from": previous, "to": outcome.status, "event_type": transition.event_type, "event_id": event_id,
            })
        recorded = RecordedCheck(monitor_id, result.id, previous, outcome.status, event_id, alert_id)
        db.commit()
        return recorded


def load_check_response(monitor_id: int, result_id: int, user: User):
    from app.schemas.monitor import CheckNowResponse, CheckResultOut

    with SessionLocal() as db:
        monitor = get_or_404(db, monitor_id)
        result = db.get(CheckResult, result_id)
        return CheckNowResponse(monitor=to_out(monitor, user), result=CheckResultOut.model_validate(result))
