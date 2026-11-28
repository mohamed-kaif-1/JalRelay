"""FastAPI entry point for the JalRelay runtime."""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    application = FastAPI(title="JalRelay", version="1.0.0")
    application.state.settings = settings or Settings.from_env()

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
