"""Shared fixtures. Tests use the real native library; nothing here substitutes it."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture()
def qshield_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A private QSHIELD_HOME so tests never touch the user's key store."""
    monkeypatch.setenv("QSHIELD_HOME", str(tmp_path / "home"))
    return tmp_path / "home"
