"""FastAPI entry point for the JalRelay runtime."""

from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse

from app.api.errors import ApiError, api_error_handler, not_found_handler, validation_handler
from app.api.lookup import router as lookup_router
from app.api.reports import router as reports_router
from app.api.sessions import router as sessions_router
from app.contracts import CONTRACT_VERSION, ProviderCapabilities
from app.core.presenter import LocalPresenter
from app.core.security import BrowserBoundary
from app.settings import Settings
from app.storage.database import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()
    database = Database(config.database_path)

    @asynccontextmanager
    async def lifespan(_application: FastAPI):
        database.initialize()
        yield

    application = FastAPI(title="JalRelay", version=CONTRACT_VERSION, lifespan=lifespan)
    application.state.settings = config
    application.state.database = database
    application.state.timezone = ZoneInfo(config.timezone)
    application.state.presenter = LocalPresenter()
    application.state.provider_capabilities = ProviderCapabilities(
        transcription=False, extraction=False, synthesis=False
    )
    application.add_middleware(BrowserBoundary, origin=config.origin)
    application.add_exception_handler(ApiError, api_error_handler)
    application.add_exception_handler(RequestValidationError, validation_handler)
    application.add_exception_handler(404, not_found_handler)
    application.include_router(sessions_router, prefix="/api/v1")
    application.include_router(reports_router, prefix="/api/v1")
    application.include_router(lookup_router, prefix="/api/v1")

    @application.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/", response_class=HTMLResponse)
    def main_screen() -> str:
        return (
            '<!doctype html><html lang="en"><meta charset="utf-8"><title>JalRelay</title>'
            "<main><h1>JalRelay</h1><p>Synthetic water-test handoff demo.</p></main></html>"
        )

    return application


app = create_app()
