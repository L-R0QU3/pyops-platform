"""Crea (o promueve) el primer usuario administrador.

Uso:
    python -m app.scripts.create_admin --email tu@correo.com --name "Tu Nombre"
La contraseña se pide por teclado (no queda en el historial de comandos). Para automatizar:
    PYOPS_ADMIN_PASSWORD=... python -m app.scripts.create_admin --email ... --name ...
"""

import argparse
import getpass
import os
import sys

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Role, User
from app.models.enums import RoleName
from app.schemas.user import validate_password_strength
from app.services.audit import log_action


def main() -> int:
    parser = argparse.ArgumentParser(description="Crear usuario administrador de PyOps")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    try:
        email = validate_email(args.email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        print(f"Correo inválido: {exc}", file=sys.stderr)
        return 1

    password = os.environ.get("PYOPS_ADMIN_PASSWORD")
    if password is None:
        password = getpass.getpass("Contraseña: ")
        if password != getpass.getpass("Repite la contraseña: "):
            print("Las contraseñas no coinciden", file=sys.stderr)
            return 1
    try:
        validate_password_strength(password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == RoleName.ADMIN.value))
        if role is None:
            print("Roles no inicializados: ejecuta primero `alembic upgrade head`", file=sys.stderr)
            return 1
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, full_name=args.name.strip(), hashed_password=hash_password(password), role_id=role.id)
            db.add(user)
            db.flush()
            action = "admin_created"
        else:
            user.hashed_password = hash_password(password)
            user.role_id = role.id
            user.is_active = True
            action = "admin_promoted"
        log_action(db, action, user.id, "user", user.id, {"email": email, "via": "cli"})
        db.commit()
    print(f"Administrador listo: {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
