"""Shared pytest fixtures with Windows-safe in-process ASGI HTTP client (zero socketpair hang)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from qshield.config import QShieldSettings
from qshield.server.app import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class InProcessASGIClient:
    """Synchronous facade over httpx.AsyncClient + ASGITransport (safe on Windows)."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        async def _call() -> httpx.Response:
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(_call())

    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", path, **kwargs)


@pytest.fixture()
def isolated_app(tmp_path: Path) -> FastAPI:
    """Create an isolated QShield FastAPI app backed by a temporary SQLite DB."""
    db_file = tmp_path / "test_qshield.db"
    settings = QShieldSettings(
        db_url=f"sqlite:///{db_file.as_posix()}",
        workspace_root=PROJECT_ROOT,
        auto_seed=True,
    )
    app = create_app(settings)
    yield app
    app.state.container.db.close()


@pytest.fixture()
def client(isolated_app: FastAPI) -> InProcessASGIClient:
    """Return Windows-safe in-process ASGI client bound to isolated_app."""
    return InProcessASGIClient(isolated_app)
