from sqlalchemy.orm import Session

from app.models import AuditLog

_SENSITIVE = {"password", "hashed_password", "token", "access_token", "secret"}


def log_action(
    db: Session,
    action: str,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | str | None = None,
    details: dict | None = None,
) -> None:
    """Registra una operación en auditoría. Elimina claves sensibles de `details`."""
    clean = {k: v for k, v in (details or {}).items() if k.lower() not in _SENSITIVE}
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=clean or None,
        )
    )
