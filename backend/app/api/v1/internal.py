"""Endpoints para servicios externos (no para el navegador)."""

import hmac

from fastapi import APIRouter, Header, HTTPException, status

from app.automation.runner import run_due_automations
from app.core.config import get_settings

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


@router.post("/run-due")
async def run_due(x_cron_secret: str | None = Header(default=None)) -> dict:
    """Ejecuta UNA vez el ciclo del planificador (tareas vencidas, incluido el monitoreo) y espera a que termine.

    Pensado para un cron externo cuando el servicio puede dormirse (plan gratuito de Render): la propia petición
    lo despierta y hace el trabajo pendiente. Es seguro aunque el planificador interno también esté activo: el
    reclamo en BD (SKIP LOCKED + arrendamiento) impide ejecutar dos veces la misma tarea.
    Sin CRON_SECRET configurado responde 404 (el endpoint "no existe").
    """
    secret = get_settings().cron_secret
    if not secret:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not Found")
    if x_cron_secret is None or not hmac.compare_digest(x_cron_secret.encode(), secret.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Secreto inválido")
    claimed = await run_due_automations(wait=True)
    return {"claimed": claimed}
