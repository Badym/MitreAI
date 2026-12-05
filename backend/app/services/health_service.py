from typing import Literal

import httpx

from app.repositories.health_repository import HealthRepository
from app.schemas.health import HealthResponse

RAG_HEALTH_TIMEOUT_S = 2.0


class HealthService:
    def __init__(
        self,
        repository: HealthRepository,
        rag_url: str | None = None,
        rag_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._repository = repository
        self._rag_url = rag_url.rstrip("/") if rag_url else None
        self._rag_transport = rag_transport

    async def _check_rag(self) -> Literal["ok", "unavailable", "mock"]:
        if not self._rag_url:
            return "mock"
        try:
            async with httpx.AsyncClient(
                timeout=RAG_HEALTH_TIMEOUT_S, transport=self._rag_transport
            ) as client:
                response = await client.get(f"{self._rag_url}/api/health")
                return "ok" if response.status_code == 200 else "unavailable"
        except httpx.HTTPError:
            return "unavailable"

    async def check(self) -> HealthResponse:
        db_ok = await self._repository.ping()
        rag_status = await self._check_rag()
        if db_ok:
            return HealthResponse(status="ok", database="ok", rag=rag_status)
        return HealthResponse(status="error", database="unavailable", rag=rag_status)
