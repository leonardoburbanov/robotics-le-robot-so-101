"""Non-blocking live state for the Vite viewer over a local WebSocket."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
from contextlib import asynccontextmanager
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

HOST = "127.0.0.1"
PORT = 8765

_lock = threading.Lock()
_state: dict[str, Any] = {"stage": "idle", "message": "esperando"}
_loop: asyncio.AbstractEventLoop | None = None
_clients: set[Any] = set()
_started = False


def publish(event: dict[str, Any]) -> None:
    """Merge event into the shared state and push to connected browsers."""
    with _lock:
        _state.update(event)
        payload = json.dumps(_state, ensure_ascii=False)
    loop = _loop
    if loop is None:
        return
    asyncio.run_coroutine_threadsafe(_broadcast(payload), loop)


def snapshot() -> dict[str, Any]:
    """Return a copy of the latest state."""
    with _lock:
        return dict(_state)


async def _broadcast(payload: str) -> None:
    """Send one JSON string to every open WebSocket."""
    dead: list[Any] = []
    for ws in list(_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _clients.discard(ws)


def start(
    host: str = HOST,
    port: int = PORT,
    configure: Callable[[FastAPI], None] | None = None,
) -> None:
    """Start FastAPI + uvicorn in a daemon thread. Safe to call once.

    configure receives the app so other modules can add their routes (see so101.serve).

    Binds the port on this thread first, so a busy 8765 stops the program
    before the robot is touched.
    """
    global _started
    if _started:
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, port))
        sock.listen(128)
    except OSError as error:
        sock.close()
        raise SystemExit(
            f"El puerto {port} ya está en uso. Cierra el otro so101.watch y vuelve a correr."
        ) from error

    ready = threading.Event()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        ready.set()
        yield

    app = FastAPI(lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if configure is not None:
        configure(app)

    @app.get("/state")
    def get_state() -> dict[str, Any]:
        return snapshot()

    @app.websocket("/ws")
    async def ws_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        _clients.add(websocket)
        await websocket.send_text(json.dumps(snapshot(), ensure_ascii=False))
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            _clients.discard(websocket)

    def run() -> None:
        global _loop
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)

        def _quiet_reset(loop: asyncio.AbstractEventLoop, context: dict) -> None:
            if isinstance(context.get("exception"), ConnectionResetError):
                return
            loop.default_exception_handler(context)

        _loop.set_exception_handler(_quiet_reset)
        config = uvicorn.Config(app, log_level="warning")
        server = uvicorn.Server(config)
        _loop.run_until_complete(server.serve(sockets=[sock]))

    thread = threading.Thread(target=run, name="so101-live", daemon=True)
    thread.start()
    if not ready.wait(5):
        raise SystemExit(f"El visor no llegó a escuchar en {host}:{port}.")
    _started = True
    print(f"visor en ws://{host}:{port}/ws", flush=True)
