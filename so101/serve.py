"""Control panel API: one robot job at a time, started from the Vite viewer.

Run with `uv run python -m so101.serve`. The same port also carries the live WebSocket
that watch.py publishes to, so the panel and the monitor share one process.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from so101 import calibrate, live, motion, paths, see, table, teach, watch
from so101.operator import Cancelled, Pick, WebOperator

CALIB_KEYS = {"click", "s", "w", "undo", "enter", "quit"}
_lock = threading.Lock()
_job: dict[str, Any] = {"name": None, "status": "idle", "error": None}
_stop: threading.Event | None = None
_web = WebOperator(publish=live.publish)


class CalibEvent(BaseModel):
    """One click or key sent from the panel to the running calibration step."""

    kind: str
    x: float = 0.0
    y: float = 0.0


class KeyBody(BaseModel):
    """OpenRouter key sent from the settings view."""

    key: str


def _start(name: str, target: Callable[[threading.Event], object]) -> dict[str, Any]:
    """Run one robot job in a thread. A second request gets 409 until the first ends."""
    global _stop
    with _lock:
        if _job["status"] == "running":
            raise HTTPException(status_code=409, detail=f"ocupado: {_job['name']}")
        stop = threading.Event()
        _stop = stop
        _job.update(name=name, status="running", error=None)
        snapshot = dict(_job)
    live.publish({"job": snapshot})
    threading.Thread(target=_run, args=(name, target, stop), daemon=True).start()
    return snapshot


def _finish(name: str) -> dict[str, bool]:
    """Ask the running job to stop between steps: teach saves its pose, monitor returns."""
    with _lock:
        if _job["name"] != name or _stop is None:
            raise HTTPException(status_code=409, detail=f"no corre {name}")
        _stop.set()
    return {"ok": True}


def _run(name: str, target: Callable[[threading.Event], object], stop: threading.Event) -> None:
    """Worker thread: run the job, then release the robot lock and tell the panel."""
    error: str | None = None
    try:
        target(stop)
    except Cancelled as exc:
        error = f"cancelado: {exc}"
    except BaseException as exc:  # scripts end with SystemExit; keep the panel alive
        error = str(exc) or type(exc).__name__
        traceback.print_exc()
    finally:
        with _lock:
            _job.update(name=None, status="idle", error=error)
            done = dict(_job)
        live.publish({"job": done, "calib": None})


def _open_leader_console(stop: threading.Event) -> None:
    """Run the official LeRobot leader calibration in its own console and wait for it to end."""
    command = [
        "uv",
        "run",
        "lerobot-calibrate",
        "--teleop.type=so101_leader",
        f"--teleop.port={teach.LEADER_PORT}",
        f"--teleop.id={teach.LEADER_ID}",
    ]
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    process = subprocess.Popen(command, cwd=paths.ROOT, creationflags=flags)
    while process.poll() is None and not stop.is_set():
        time.sleep(0.5)
    if process.poll() is None:
        process.terminate()


def _vision(stop: threading.Event) -> None:
    """Take one photo, check the marker against the sheet, and ask the model for its sentence."""
    see.load_env()
    if not os.environ.get("OPENROUTER_API_KEY"):
        raise RuntimeError("falta la clave de OpenRouter en Ajustes")
    model, data = motion.load()
    cam = see.open_cam()
    try:
        frame = see.latest_frame(cam)
    finally:
        cam.disconnect()
    layout = table.put_calibrated(model, data, frame)
    inside = table.covered(model, data)
    vision: dict[str, Any] = {
        "inside": inside,
        "model": see.MODEL,
        "photo_jpeg": see.jpeg_b64(layout["drawn"]),
        "choice": None,
        "map": None,
    }
    if not inside:
        context = see.pose_text(model, data)
        vision["map"] = context
        vision["choice"] = see.decide(see.jpeg_b64(frame), context)
    live.publish({"vision": vision})


def _write_env(name: str, value: str) -> None:
    """Set one NAME=value line in .env and keep the other lines."""
    lines = paths.ENV.read_text(encoding="utf-8").splitlines() if paths.ENV.is_file() else []
    kept = [line for line in lines if not line.startswith(f"{name}=")]
    kept.append(f"{name}={value}")
    paths.ENV.write_text("\n".join(kept) + "\n", encoding="utf-8")


def _routes(app: FastAPI) -> None:
    """Register the panel routes on the FastAPI app that so101.live serves."""

    @app.get("/jobs")
    def jobs() -> dict[str, Any]:
        return dict(_job)

    @app.post("/jobs/leader")
    def leader() -> dict[str, Any]:
        return _start("leader", _open_leader_console)

    @app.post("/jobs/teach")
    def teach_start() -> dict[str, Any]:
        return _start("teach", teach.teach)

    @app.post("/jobs/teach/save")
    def teach_save() -> dict[str, bool]:
        return _finish("teach")

    @app.post("/jobs/zero-pose")
    def zero_pose() -> dict[str, Any]:
        return _start("zero-pose", lambda _stop: calibrate.calibrate_zero_pose(_web))

    @app.post("/jobs/hover")
    def hover() -> dict[str, Any]:
        return _start("hover", lambda _stop: calibrate.calibrate_hover(_web))

    @app.post("/jobs/touch-z")
    def touch_z() -> dict[str, Any]:
        return _start("touch-z", lambda _stop: calibrate.calibrate_touch_z(_web))

    @app.post("/jobs/vision")
    def vision() -> dict[str, Any]:
        return _start("vision", _vision)

    @app.post("/monitor/start")
    def monitor_start() -> dict[str, Any]:
        return _start("monitor", lambda stop: watch.main(stop))

    @app.post("/monitor/stop")
    def monitor_stop() -> dict[str, bool]:
        return _finish("monitor")

    @app.post("/calib/event")
    def calib_event(body: CalibEvent) -> dict[str, bool]:
        if body.kind not in CALIB_KEYS:
            raise HTTPException(status_code=400, detail=f"accion desconocida: {body.kind}")
        _web.push(Pick(body.kind, body.x, body.y))
        return {"ok": True}

    @app.get("/settings")
    def settings() -> dict[str, Any]:
        see.load_env()
        return {
            "openrouter": bool(os.environ.get("OPENROUTER_API_KEY")),
            "model": see.MODEL,
            "signup_url": "https://openrouter.ai/",
        }

    @app.get("/status")
    def status() -> dict[str, Any]:
        """Report which setup artifacts exist on disk so the onboarding quest map reflects real progress."""
        see.load_env()
        return {
            "openrouter": bool(os.environ.get("OPENROUTER_API_KEY")),
            "profile": paths.PROFILE.is_file(),
            "calib": paths.CALIB.is_file(),
            "tips": paths.TIPS.is_file(),
            "grasp": paths.GRASP_POSE.is_file(),
            "model": see.MODEL,
            "leader_port": teach.LEADER_PORT,
            "follower_port": teach.FOLLOWER_PORT,
        }

    @app.put("/settings/openrouter")
    def put_openrouter(body: KeyBody) -> dict[str, bool]:
        key = body.key.strip()
        if not key:
            raise HTTPException(status_code=400, detail="clave vacía")
        _write_env("OPENROUTER_API_KEY", key)
        os.environ["OPENROUTER_API_KEY"] = key
        return {"openrouter": True}


def main() -> None:
    """Serve the panel API and the live socket on 127.0.0.1:8765."""
    live.start(configure=_routes)
    print("panel API lista en http://127.0.0.1:8765 · abre el visor con pnpm dev")
    threading.Event().wait()


if __name__ == "__main__":
    main()
