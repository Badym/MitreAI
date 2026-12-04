from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.dependencies import KnowledgeBaseDep

router = APIRouter(prefix="/health", tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    attack_version: str


@router.get("", summary="Stan serwisu i wczytana wersja ATT&CK")
def get_health(kb: KnowledgeBaseDep) -> HealthResponse:
    return HealthResponse(status="ok", attack_version=kb.info.version)
