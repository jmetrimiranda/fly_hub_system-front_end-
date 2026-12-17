"""Agrega os routers de domínio sob o prefixo /api/v1."""

from fastapi import APIRouter

from app.api.v1.routes import (
    admin,
    auth,
    dashboard,
    datasets,
    flight,
    health,
    inspections,
    model,
)

api_router = APIRouter()
# Antes de tudo, e por bom motivo: é a única porta aberta junto com o health
# check. Todo o resto passa pelo `SessionGuard` — ver `api/middleware.py`.
api_router.include_router(auth.router)
api_router.include_router(health.router)
api_router.include_router(dashboard.router)
api_router.include_router(flight.router)
api_router.include_router(datasets.router)
api_router.include_router(model.router)
api_router.include_router(inspections.router)
api_router.include_router(admin.router)
