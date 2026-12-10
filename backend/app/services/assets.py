from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.models import Asset, User
from app.repositories import assets as repo
from app.schemas.asset import AssetCreate, AssetUpdate
from app.services import monitors as monitor_service
from app.services.audit import log_action

_DUP_CODE = "Ya existe un activo con ese código de inventario"


def _jsonable(value):
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and len(value) > 200:
        return value[:200] + "…"  # no llenar la auditoría con textos largos
    return value


def get_or_404(db: Session, asset_id: int) -> Asset:
    asset = repo.get_by_id(db, asset_id)
    if asset is None:
        raise NotFoundError("Activo no encontrado")
    return asset


def _flush_unique(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError(_DUP_CODE) from None


def create_asset(db: Session, data: AssetCreate, actor: User) -> Asset:
    if repo.get_by_code(db, data.inventory_code):
        raise ConflictError(_DUP_CODE)
    asset = Asset(**data.model_dump(mode="python"), created_by=actor.id)
    asset.status = data.status.value
    db.add(asset)
    _flush_unique(db)
    log_action(db, "asset_created", actor.id, "asset", asset.id, {"name": asset.name, "inventory_code": asset.inventory_code})
    db.commit()
    db.refresh(asset)
    return asset


def update_asset(db: Session, asset: Asset, data: AssetUpdate, actor: User) -> Asset:
    if asset.is_archived:
        raise ConflictError("El activo está archivado: restáuralo para poder editarlo")
    changes = data.model_dump(exclude_unset=True, mode="python")
    if "status" in changes:
        changes["status"] = changes["status"].value

    new_code = changes.get("inventory_code")
    if new_code and new_code != asset.inventory_code and repo.get_by_code(db, new_code):
        raise ConflictError(_DUP_CODE)

    acquisition = changes.get("acquisition_date", asset.acquisition_date)
    warranty = changes.get("warranty_until", asset.warranty_until)
    if acquisition and warranty and warranty < acquisition:
        raise DomainError("La garantía no puede terminar antes de la fecha de adquisición")

    diff = {}
    for field, new in changes.items():
        old = getattr(asset, field)
        if old != new:
            diff[field] = {"from": _jsonable(old), "to": _jsonable(new)}
            setattr(asset, field, new)

    if diff:
        _flush_unique(db)
        log_action(db, "asset_updated", actor.id, "asset", asset.id, {"changes": diff})
        db.commit()
        db.refresh(asset)
    return asset


def archive_asset(db: Session, asset: Asset, actor: User) -> Asset:
    """Eliminación lógica: el activo y su historial se conservan."""
    if not asset.is_archived:
        asset.is_archived = True
        paused = monitor_service.pause_for_asset(db, asset.id, actor.id)  # sus monitores se pausan
        log_action(db, "asset_archived", actor.id, "asset", asset.id, {"name": asset.name, "monitors_paused": paused})
        db.commit()
        db.refresh(asset)
    return asset


def restore_asset(db: Session, asset: Asset, actor: User) -> Asset:
    if asset.is_archived:
        asset.is_archived = False  # sus monitores NO se reactivan solos: el usuario decide
        log_action(db, "asset_restored", actor.id, "asset", asset.id, {"name": asset.name})
        db.commit()
        db.refresh(asset)
    return asset
