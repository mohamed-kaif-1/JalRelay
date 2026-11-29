"""FastAPI entry point for the JalRelay runtime."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.errors import ApiError, api_error_handler, not_found_handler, validation_handler
from app.api.lookup import router as lookup_router
from app.api.reports import router as reports_router
from app.api.sessions import router as sessions_router
from app.api.voice import router as voice_router
from app.contracts import CONTRACT_VERSION, Presenter, ProviderCapabilities, VoiceGateway
from app.core.presenter import LocalPresenter
from app.core.security import BrowserBoundary
from app.core.usage import VoiceLimits
from app.settings import Settings
from app.storage.database import Database

APP_DIRECTORY = Path(__file__).resolve().parent
STATIC_DIRECTORY = APP_DIRECTORY / "static"
OPENAPI_PATH = APP_DIRECTORY.parent / "contracts" / "openapi.json"


def create_app(
    settings: Settings | None = None,
    voice_gateway: VoiceGateway | None = None,
    presenter: Presenter | None = None,
) -> FastAPI:
    config = settings or Settings.from_env()
    database = Database(config.database_path)

    @asynccontextmanager
    async def lifespan(_application: FastAPI):
        database.initialize()
        yield

    application = FastAPI(title="JalRelay", version=CONTRACT_VERSION, lifespan=lifespan)
    schema = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))

    def shared_openapi() -> dict:
        return schema

    application.openapi = shared_openapi
    application.state.settings = config
    application.state.database = database
    application.state.timezone = ZoneInfo(config.timezone)
    application.state.presenter = presenter if presenter is not None else LocalPresenter()
    if voice_gateway is None and (config.sarvam_api_key or config.gemini_api_key):
        from app.voice.gemini import GeminiExtractor
        from app.voice.pipeline import JalRelayVoiceGateway
        from app.voice.sarvam import SarvamClient

        voice_gateway = JalRelayVoiceGateway(
            sarvam=SarvamClient(
                api_key=config.sarvam_api_key,
                stt_model=config.sarvam_stt_model,
                tts_model=config.sarvam_tts_model,
                tts_voice=config.sarvam_tts_voice,
                timeout_seconds=config.provider_timeout_seconds,
            ),
            gemini=GeminiExtractor(
                api_key=config.gemini_api_key,
                model=config.gemini_model,
                timeout_seconds=config.provider_timeout_seconds,
            ),
        )

    application.state.voice_gateway = voice_gateway
    application.state.voice_limits = VoiceLimits(config, database, application.state.timezone)
    if voice_gateway is not None:
        if hasattr(voice_gateway, "capabilities"):
            caps = voice_gateway.capabilities()
            capabilities = ProviderCapabilities(
                transcription=bool(caps.get("stt")),
                extraction=bool(caps.get("extraction")),
                synthesis=bool(caps.get("tts")),
            )
        else:
            capabilities = ProviderCapabilities(transcription=True, extraction=True, synthesis=True)
    else:
        capabilities = ProviderCapabilities(transcription=False, extraction=False, synthesis=False)
    application.state.provider_capabilities = capabilities
    application.add_middleware(BrowserBoundary, origin=config.origin)
    application.add_exception_handler(ApiError, api_error_handler)
    application.add_exception_handler(RequestValidationError, validation_handler)
    application.add_exception_handler(404, not_found_handler)
    application.include_router(sessions_router, prefix="/api/v1")
    application.include_router(reports_router, prefix="/api/v1")
    application.include_router(lookup_router, prefix="/api/v1")
    application.include_router(voice_router, prefix="/api/v1")

    @application.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    if STATIC_DIRECTORY.is_dir():
        application.mount("/static", StaticFiles(directory=STATIC_DIRECTORY), name="static")

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def main_screen() -> Response:
        index = STATIC_DIRECTORY / "index.html"
        if index.is_file():
            return FileResponse(index, media_type="text/html")
        return HTMLResponse(
            '<!doctype html><html lang="en"><meta charset="utf-8"><title>JalRelay</title>'
            "<main><h1>JalRelay</h1><p>Synthetic water-test handoff demo.</p></main></html>"
        )

    return application


app = create_app()
