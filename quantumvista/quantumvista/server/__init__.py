"""Local JSON API (needs the "server" extra: pip install "./quantumvista[server]")."""

from .app import LOOPBACK, create_app

__all__ = ["LOOPBACK", "create_app"]
