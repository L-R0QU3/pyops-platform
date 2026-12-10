"""Solicitudes de demo: alta pública (sin sesión) y bandeja para administradores."""

import logging
from datetime import datetime, timezone
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.net import client_ip
from app.core.ratelimit import RateLimiter
from app.db.session import get_db
from app.models import DemoRequest, User
from app.schemas.demo_request import (
    DemoRequestAccepted,
    DemoRequestCreate,
    DemoRequestOut,
    DemoRequestPage,
    DemoRequestUpdate,
)
from app.services.audit import log_action

router = APIRouter(prefix="/demo-requests", tags=["demo-requests"])
logger = logging.getLogger("pyops.demo_requests")
admin_only = require_roles()

ACCEPTED = "¡Gracias! Te escribiremos en menos de 2 días hábiles para coordinar la demo."
# Endpoint público: tope por IP (5 por hora) y tope global (200 por hora) para que un abuso no llene la tabla.
per_ip = RateLimiter(5, window_seconds=3600)
global_cap = RateLimiter(200, window_seconds=3600)


def reset_demo_limits() -> None:
    per_ip.reset()
    global_cap.reset()


@router.post("", response_model=DemoRequestAccepted, status_code=status.HTTP_201_CREATED)
def create_demo_request(payload: DemoRequestCreate, request: Request, db: Session = Depends(get_db)) -> DemoRequestAccepted:
    ip = client_ip(request)
    if not per_ip.allow(ip or "desconocida") or not global_cap.allow("all"):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Recibimos demasiadas solicitudes. Inténtalo de nuevo en una hora.",
            headers={"Retry-After": "3600"},
        )
    if payload.website:  # trampa rellenada: es un bot. Se responde igual para no darle pistas, sin guardar.
        logger.info("Solicitud de demo descartada (honeypot) desde %s", ip)
        return DemoRequestAccepted(message=ACCEPTED)
    db.add(DemoRequest(
        name=payload.name, email=payload.email, company=payload.company, message=payload.message, ip_address=ip,
    ))
    db.commit()
    return DemoRequestAccepted(message=ACCEPTED)


@router.get("", response_model=DemoRequestPage)
def list_demo_requests(
    handled: bool | None = Query(None, description="true = atendidas, false = pendientes, vacío = todas"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
) -> DemoRequestPage:
    query = select(DemoRequest)
    if handled is not None:
        query = query.where(DemoRequest.is_handled.is_(handled))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    pending = db.scalar(select(func.count()).select_from(DemoRequest).where(DemoRequest.is_handled.is_(False))) or 0
    rows = db.scalars(
        query.order_by(DemoRequest.created_at.desc(), DemoRequest.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return DemoRequestPage(
        items=[DemoRequestOut.model_validate(r) for r in rows], total=total, pending=pending,
        page=page, page_size=page_size, pages=ceil(total / page_size) if total else 0,
    )


@router.patch("/{request_id}", response_model=DemoRequestOut)
def update_demo_request(
    request_id: int, payload: DemoRequestUpdate, db: Session = Depends(get_db), user: User = Depends(admin_only)
) -> DemoRequestOut:
    item = db.get(DemoRequest, request_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Solicitud no encontrada")
    if item.is_handled != payload.is_handled:
        item.is_handled = payload.is_handled
        item.handled_by = user.id if payload.is_handled else None
        item.handled_at = datetime.now(timezone.utc) if payload.is_handled else None
        log_action(db, "demo_request_handled" if payload.is_handled else "demo_request_reopened", user.id,
                   "demo_request", item.id, {"email": item.email})
        db.commit()
        db.refresh(item)
    return DemoRequestOut.model_validate(item)
