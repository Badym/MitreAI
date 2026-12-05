import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.controllers import api_router
from app.core.config import get_settings
from app.core.error_handlers import register_error_handlers
from app.services import Services, build_services_from_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")


def create_app(services: Services | None = None) -> FastAPI:
    """services podaje się w testach; w aplikacji powstają przy starcie z konfiguracji."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.services = services or build_services_from_settings(get_settings())
        yield

    app = FastAPI(
        title=get_settings().app_name,
        version="0.2.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
