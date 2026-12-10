import asyncio
from math import ceil
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.automation import runner
from app.automation.runtime import running_tasks
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models import User
from app.models.enums import RoleName
from app.schemas.automation import (
    AutomationCreate, AutomationOut, AutomationRunPage, AutomationTypeOut, AutomationUpdate, RunNowResponse,
)
from app.services import automations as service

router = APIRouter(prefix="/automations", tags=["automations"])
can_operate = require_roles(RoleName.TECHNICIAN)  # técnico y administrador: habilitar/deshabilitar y ejecutar ahora
admin_only = require_roles()  # crear, eliminar y cambiar configuración o frecuencia


@router.get("/types", response_model=list[AutomationTypeOut])
def list_types(_: User = Depends(get_current_user)) -> list[AutomationTypeOut]:
    """Catálogo CERRADO de operaciones disponibles. No existe ninguna forma de ejecutar comandos ni código propio."""
    return service.type_catalog()


@router.get("/runs", response_model=AutomationRunPage)
def list_runs(
    task_id: int | None = None,
    status_filter: Literal["OK", "WARNING", "ERROR"] | None = Query(None, alias="status"),
    trigger: Literal["schedule", "manual"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AutomationRunPage:
    rows, total = service.list_runs(db, task_id=task_id, status=status_filter, trigger=trigger, page=page, page_size=page_size)
    return AutomationRunPage(
        items=[service.run_out(run, name) for run, name in rows], total=total, page=page, page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.get("", response_model=list[AutomationOut])
def list_automations(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[AutomationOut]:
    return [service.to_out(t) for t in service.list_tasks(db)]


@router.post("", response_model=AutomationOut, status_code=201)
def create_automation(payload: AutomationCreate, db: Session = Depends(get_db), actor: User = Depends(admin_only)) -> AutomationOut:
    return service.to_out(service.create_task(db, payload, actor))


@router.get("/{task_id}", response_model=AutomationOut)
def get_automation(task_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> AutomationOut:
    return service.to_out(service.get_or_404(db, task_id))


@router.patch("/{task_id}", response_model=AutomationOut)
def update_automation(task_id: int, payload: AutomationUpdate, db: Session = Depends(get_db), actor: User = Depends(can_operate)) -> AutomationOut:
    from fastapi import HTTPException, status

    # Un técnico solo puede habilitar/deshabilitar; nombre, frecuencia y configuración (retención de datos) son del administrador.
    if actor.role.name != RoleName.ADMIN.value and payload.model_fields_set - {"is_enabled"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Solo un administrador puede modificar la configuración de las tareas")
    return service.to_out(service.update_task(db, service.get_or_404(db, task_id), payload, actor))


@router.delete("/{task_id}", status_code=204)
def delete_automation(task_id: int, db: Session = Depends(get_db), actor: User = Depends(admin_only)) -> None:
    service.delete_task(db, service.get_or_404(db, task_id), actor)


@router.post("/{task_id}/run", response_model=RunNowResponse)
async def run_now(task_id: int, actor: User = Depends(can_operate)) -> RunNowResponse:
    """Ejecución manual controlada: límite por usuario, una sola ejecución a la vez y tiempo máximo por tipo."""
    await asyncio.to_thread(service.prepare_manual_run, task_id, actor.id)
    try:
        record = await runner.execute_task(task_id, trigger="manual", user_id=actor.id)
    finally:
        running_tasks.end(task_id)
    if record is None or record.run_id is None:
        raise NotFoundError("Tarea no encontrada")
    return await asyncio.to_thread(service.get_run_response, record.run_id, task_id)
