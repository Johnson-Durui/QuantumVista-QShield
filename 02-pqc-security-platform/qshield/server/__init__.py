"""FastAPI HTTP/WebSocket Server for 量盾 QShield PQC Enterprise v2.0."""

from qshield.server.app import create_app

__all__ = ["create_app"]
