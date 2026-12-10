from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, User

SORT_FIELDS = {
    "name": Asset.name,
    "inventory_code": Asset.inventory_code,
    "asset_type": Asset.asset_type,
    "status": Asset.status,
    "created_at": Asset.created_at,
}
SEARCH_COLUMNS = (
    Asset.name, Asset.inventory_code, Asset.serial_number, Asset.ip_address, Asset.responsible,
    Asset.location, Asset.manufacturer, Asset.model,
)


def _escape_like(text: str) -> str:
    # % y _ escritos por el usuario se buscan literalmente, no como comodines.
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_by_id(db: Session, asset_id: int) -> Asset | None:
    return db.get(Asset, asset_id)


def get_by_code(db: Session, code: str) -> Asset | None:
    return db.scalar(select(Asset).where(Asset.inventory_code == code))


def list_assets(
    db: Session, *, q: str | None, asset_type: str | None, status: str | None, archived: bool,
    sort: str, order: str, page: int, page_size: int,
) -> tuple[list[Asset], int]:
    conditions = [Asset.is_archived.is_(archived)]
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(or_(*(col.ilike(pattern, escape="\\") for col in SEARCH_COLUMNS)))
    if asset_type:
        conditions.append(func.lower(Asset.asset_type) == asset_type.strip().lower())
    if status:
        conditions.append(Asset.status == status)

    total = db.scalar(select(func.count()).select_from(Asset).where(*conditions)) or 0
    column = SORT_FIELDS[sort]
    ordering = column.desc() if order == "desc" else column.asc()
    rows = db.scalars(
        select(Asset).where(*conditions).order_by(ordering, Asset.id.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total


def distinct_types(db: Session) -> list[str]:
    return list(db.scalars(select(Asset.asset_type).where(Asset.is_archived.is_(False)).distinct().order_by(Asset.asset_type)))


def history(db: Session, asset_id: int, limit: int = 100):
    return db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, AuditLog.user_id == User.id)
        .where(AuditLog.entity_type == "asset", AuditLog.entity_id == str(asset_id))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    ).all()
