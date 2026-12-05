import httpx
from httpx import ASGITransport, AsyncClient

from app.dependencies import get_health_repository, get_health_service
from app.main import create_app
from app.services.health_service import HealthService


class FakeHealthRepository:
    def __init__(self, reachable: bool) -> None:
        self._reachable = reachable

    async def ping(self) -> bool:
        return self._reachable


def build_client(
    database_reachable: bool,
    rag_url: str | None = None,
    rag_status_code: int | None = None,
) -> AsyncClient:
    app = create_app()
    repo = FakeHealthRepository(database_reachable)
    app.dependency_overrides[get_health_repository] = lambda: repo
    if rag_url is not None:

        def handler(request: httpx.Request) -> httpx.Response:
            if rag_status_code is None:
                raise httpx.ConnectError("connection refused", request=request)
            return httpx.Response(rag_status_code, json={"status": "ok"})

        app.dependency_overrides[get_health_service] = lambda: HealthService(
            repo, rag_url=rag_url, rag_transport=httpx.MockTransport(handler)
        )
    else:
        app.dependency_overrides[get_health_service] = lambda: HealthService(repo, rag_url=None)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_health_returns_ok_when_database_reachable() -> None:
    async with build_client(database_reachable=True) as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "rag": "mock"}


async def test_health_reports_rag_availability() -> None:
    async with build_client(True, rag_url="http://rag:8000", rag_status_code=200) as client:
        ok = await client.get("/api/health")
    assert ok.status_code == 200
    assert ok.json() == {"status": "ok", "database": "ok", "rag": "ok"}

    async with build_client(True, rag_url="http://rag:8000", rag_status_code=None) as client:
        down = await client.get("/api/health")
    assert down.status_code == 200
    assert down.json() == {"status": "ok", "database": "ok", "rag": "unavailable"}


async def test_health_returns_503_when_database_unavailable() -> None:
    async with build_client(database_reachable=False) as client:
        response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable", "rag": "mock"}


async def test_swagger_is_served_under_api_prefix() -> None:
    async with build_client(database_reachable=True) as client:
        response = await client.get("/api/openapi.json")

    assert response.status_code == 200
    assert "/api/health" in response.json()["paths"]
