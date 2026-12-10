from fastapi import APIRouter

from app.api.v1 import assets, audit, auth, automations, dashboard, incidents, monitors, users

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(dashboard.router)
api_router.include_router(assets.router)
api_router.include_router(monitors.router)
api_router.include_router(incidents.events_router)
api_router.include_router(incidents.alerts_router)
api_router.include_router(incidents.history_router)
api_router.include_router(automations.router)
api_router.include_router(audit.router)
