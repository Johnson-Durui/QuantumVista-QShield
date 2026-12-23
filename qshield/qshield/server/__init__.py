"""Local HTTP API (needs the "server" extra: pip install "./qshield[server]")."""

from qshield.server.app import create_app

__all__ = ["create_app"]
