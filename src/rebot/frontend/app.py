"""The frontend's ASGI application."""

from fastapi import FastAPI

from rebot import __version__


def create_app() -> FastAPI:
    """Build the frontend application.

    Only the health endpoint exists so far; the webhook pipeline (section 4.4
    of ``docs/design.md``) is not implemented yet.
    """
    app = FastAPI(title="rebot", version=__version__, docs_url=None, redoc_url=None)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app
