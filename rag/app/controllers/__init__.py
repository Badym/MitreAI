from fastapi import APIRouter

from app.controllers import (
    analyze_controller,
    attack_controller,
    health_controller,
    search_controller,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(health_controller.router)
api_router.include_router(analyze_controller.router)
api_router.include_router(search_controller.router)
api_router.include_router(attack_controller.router)
