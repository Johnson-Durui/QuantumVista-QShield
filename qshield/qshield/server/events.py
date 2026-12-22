"""Thread-safe async WebSocket hub for real-time security & audit event streaming."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket


class EventHub:
    """Broadcasts audit/security events to all connected ``/ws/events`` clients."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, websocket: WebSocket, initial_events: list[dict[str, Any]]) -> None:
        await websocket.accept()
        self._connections.add(websocket)
        await websocket.send_text(
            json.dumps(
                {
                    "type": "connected",
                    "server": "量盾 QShield PQC Enterprise v2.0",
                    "recent_events": initial_events,
                },
                ensure_ascii=False,
            )
        )

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def _broadcast_async(self, payload_text: str) -> None:
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_text(payload_text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._connections.discard(ws)

    def publish_sync(self, event: dict[str, Any]) -> None:
        """Schedule broadcast from synchronous service code without blocking."""
        if not self._connections:
            return
        payload = json.dumps({"type": "audit_event", "event": event}, ensure_ascii=False)
        try:
            running = asyncio.get_running_loop()
            running.create_task(self._broadcast_async(payload))
            return
        except RuntimeError:
            pass
        if self._loop is not None and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._broadcast_async(payload), self._loop)
