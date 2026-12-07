import asyncio
import importlib
import importlib.metadata

import httpx2
import pytest

import rebot
from rebot.frontend.app import create_app
from rebot.secrets import MappingSecretSource
from rebot.worker.cli import main


def test_health_endpoint_reports_the_version():
    # Talks to the app over ASGI directly; Starlette's test client needs a
    # different HTTP library depending on its version.
    async def get_health() -> httpx2.Response:
        transport = httpx2.ASGITransport(app=create_app())
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/healthz")

    response = asyncio.run(get_health())
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": rebot.__version__}


def test_secret_source_matches_repositories_case_insensitively():
    source = MappingSecretSource({"Octo/Repo": "k"})
    assert source.model_key("octo/repo") == "k"
    assert source.model_key("octo/other") is None


def test_worker_rejects_an_invalid_job(tmp_path):
    with pytest.raises(ValueError, match="validation error"):
        main(["--job", "{}", "--result", str(tmp_path / "result.json")])


def test_the_version_has_a_fallback_when_running_from_a_source_checkout(monkeypatch):
    def missing(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    with monkeypatch.context() as patch:
        patch.setattr(importlib.metadata, "version", missing)
        assert importlib.reload(rebot).__version__ == "0+source"
    assert importlib.reload(rebot).__version__ != "0+source"
