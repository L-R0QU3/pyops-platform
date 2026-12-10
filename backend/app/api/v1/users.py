from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.v1.auth import to_public
from app.core.security import hash_password, sessions_cutoff
from app.db.session import get_db
from app.models import Role, User
from app.models.enums import RoleName
from app.schemas.auth import UserPublic
from app.schemas.user import UserCreate, UserUpdate
from app.services.audit import log_action

router = APIRouter(prefix="/users", tags=["users"])
admin_only = require_roles()  # solo administrador


def _role_id(db: Session, name: RoleName) -> int:
    role = db.scalar(select(Role).where(Role.name == name.value))
    if role is None:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Roles no inicializados (ejecuta las migraciones)")
    return role.id


@router.get("", response_model=list[UserPublic])
def list_users(db: Session = Depends(get_db), _: User = Depends(admin_only)) -> list[UserPublic]:
    return [to_public(u) for u in db.scalars(select(User).order_by(User.id))]


@router.post("", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Session = Depends(get_db), actor: User = Depends(admin_only)) -> UserPublic:
    email = payload.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Ya existe un usuario con ese correo")
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=_role_id(db, payload.role),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Ya existe un usuario con ese correo") from None
    log_action(db, "user_created", actor.id, "user", user.id, {"email": email, "role": payload.role.value})
    db.commit()
    db.refresh(user)
    return to_public(user)


@router.patch("/{user_id}", response_model=UserPublic)
def update_user(
    user_id: int, payload: UserUpdate, db: Session = Depends(get_db), actor: User = Depends(admin_only)
) -> UserPublic:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if user.id == actor.id:
        if payload.is_active is False:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="No puedes desactivar tu propia cuenta")
        if payload.role is not None and payload.role != RoleName.ADMIN:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="No puedes quitarte el rol de administrador")

    changes: dict = {}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        changes["full_name"] = user.full_name
    if payload.role is not None:
        user.role_id = _role_id(db, payload.role)
        changes["role"] = payload.role.value
    if payload.is_active is not None:
        user.is_active = payload.is_active
        changes["is_active"] = payload.is_active
    if payload.password is not None:
        user.hashed_password = hash_password(payload.password)
        user.tokens_valid_after = sessions_cutoff()  # una contraseña nueva expulsa las sesiones abiertas
        changes["password_changed"] = True  # nunca se guarda la contraseña

    log_action(db, "user_updated", actor.id, "user", user.id, changes)
    db.commit()
    db.refresh(user)
    return to_public(user)

