from math import ceil
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import User
from app.models.enums import AssetStatus, RoleName
from app.repositories import assets as repo
from app.schemas.asset import AssetCreate, AssetHistoryEntry, AssetOut, AssetPage, AssetUpdate
from app.services import assets as service

router = APIRouter(prefix="/assets", tags=["assets"])
can_write = require_roles(RoleName.TECHNICIAN)  # técnico y administrador


@router.get("", response_model=AssetPage)
def list_assets(
    q: str | None = Query(None, max_length=100, description="Busca en nombre, código, serie, IP, responsable, ubicación, fabricante y modelo"),
    asset_type: str | None = Query(None, max_length=60),
    status_filter: AssetStatus | None = Query(None, alias="status"),
    archived: bool = Query(False, description="true = solo archivados"),
    sort: Literal["name", "inventory_code", "asset_type", "status", "created_at"] = "name",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AssetPage:
    items, total = repo.list_assets(
        db, q=q, asset_type=asset_type, status=status_filter.value if status_filter else None,
        archived=archived, sort=sort, order=order, page=page, page_size=page_size,
    )
    return AssetPage(
        items=[AssetOut.model_validate(a) for a in items],
        total=total, page=page, page_size=page_size, pages=ceil(total / page_size) if total else 0,
    )


@router.get("/types", response_model=list[str])
def asset_types(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[str]:
    """Tipos de equipo en uso (para los filtros). Debe declararse antes de /{asset_id}."""
    return repo.distinct_types(db)


@router.post("", response_model=AssetOut, status_code=201)
def create_asset(payload: AssetCreate, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> AssetOut:
    return AssetOut.model_validate(service.create_asset(db, payload, actor))


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> AssetOut:
    return AssetOut.model_validate(service.get_or_404(db, asset_id))


@router.patch("/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: int, payload: AssetUpdate, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> AssetOut:
    asset = service.get_or_404(db, asset_id)
    return AssetOut.model_validate(service.update_asset(db, asset, payload, actor))


@router.delete("/{asset_id}", response_model=AssetOut)
def archive_asset(asset_id: int, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> AssetOut:
    """Archiva el activo (eliminación lógica). No borra datos ni historial."""
    asset = service.get_or_404(db, asset_id)
    return AssetOut.model_validate(service.archive_asset(db, asset, actor))


@router.post("/{asset_id}/restore", response_model=AssetOut)
def restore_asset(asset_id: int, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> AssetOut:
    asset = service.get_or_404(db, asset_id)
    return AssetOut.model_validate(service.restore_asset(db, asset, actor))


@router.get("/{asset_id}/history", response_model=list[AssetHistoryEntry])
def asset_history(asset_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[AssetHistoryEntry]:
    service.get_or_404(db, asset_id)
    return [
        AssetHistoryEntry(id=log.id, action=log.action, user_id=log.user_id, user_name=name, details=log.details, created_at=log.created_at)
        for log, name in repo.history(db, asset_id)
    ]
