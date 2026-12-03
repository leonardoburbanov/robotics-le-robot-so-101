"""Overhead camera, JPEG encode, and the two-task VLM decision."""

from __future__ import annotations

import base64
import json
import os
import urllib.request
from pathlib import Path

import cv2
import mujoco
import numpy as np
from lerobot.cameras.opencv.camera_opencv import OpenCVCamera
from lerobot.cameras.opencv.configuration_opencv import ColorMode, Cv2Backends, OpenCVCameraConfig

from so101 import paths
from so101 import table

INDEX = 0
MODEL = "anthropic/claude-sonnet-4.5"
PUT_INSIDE = "Pick the yellow marker outside the white paper and put it completely inside the paper."
PUT_OUTSIDE = "Pick the yellow marker inside the white paper and put it completely outside the paper."


def open_cam(index: int = INDEX) -> OpenCVCamera:
    """Open one camera at 640x480."""
    cam = OpenCVCamera(
        OpenCVCameraConfig(
            index_or_path=index,
            fps=30,
            width=640,
            height=480,
            color_mode=ColorMode.BGR,
            backend=Cv2Backends.DSHOW,
        )
    )
    cam.connect()
    return cam


def latest_frame(cam: OpenCVCamera) -> cv2.typing.MatLike:
    """Return a frame from after the camera has already been running."""
    frame = cam.read()
    for _ in range(8):
        frame = cam.read()
    return frame


def jpeg_b64(frame_bgr) -> str:
    """Encode a BGR frame as a base64 JPEG."""
    ok, buf = cv2.imencode(".jpg", frame_bgr)
    if not ok:
        raise RuntimeError("no se pudo codificar la foto")
    return base64.standard_b64encode(buf.tobytes()).decode("ascii")


def ask_images(prompt: str, photos_b64: list[str], max_tokens: int = 250) -> str:
    """Send one or more overhead photos and a prompt. Return the text reply."""
    content: list[dict] = [{"type": "text", "text": prompt}]
    for photo_b64 in photos_b64:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{photo_b64}"},
            }
        )
    body = json.dumps(
        {
            "model": MODEL,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": content}],
        }
    ).encode()
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        reply = json.load(response)
    return _message_text(reply["choices"][0]["message"])


def ask(prompt: str, photo_b64: str) -> str:
    """Send one overhead photo and a prompt. Return the text reply."""
    return ask_images(prompt, [photo_b64], max_tokens=200)


def decide(photo_b64: str, context: str = "") -> dict:
    """Ask the VLM whether the marker is inside the paper and which task applies."""
    prompt = (
        "Look at this overhead photo of a table. There is a white paper and one yellow marker.\n"
        "A white robot arm may be in the photo. Ignore the arm and the gripper.\n"
        "Answer with JSON only, no markdown:\n"
        '{"marker_inside": true or false, "task": "<one sentence>"}\n'
        "marker_inside is true when the yellow marker is lying on the white paper.\n"
        "It is false when the marker is off the paper or only touching the edge.\n"
        "If it is outside, task must be exactly:\n"
        f"{PUT_INSIDE}\n"
        "If it is inside, task must be exactly:\n"
        f"{PUT_OUTSIDE}"
    )
    if context:
        prompt += (
            "\nA geometric map of this same photo, in the virtual sheet "
            "(0 is the center, 1 is the edge):\n"
            f"{context}\n"
            "Judge the photo. Use the map only when the marker is partly hidden."
        )
    allowed = {PUT_INSIDE, PUT_OUTSIDE}
    last = ""
    for _ in range(2):
        last = _strip_fence(ask(prompt, photo_b64))
        try:
            data = json.loads(last) if last else None
        except json.JSONDecodeError:
            data = None
        if (
            isinstance(data, dict)
            and data.get("task") in allowed
            and isinstance(data.get("marker_inside"), bool)
        ):
            return data
    raise RuntimeError(f"respuesta vacía o fuera de las dos frases: {last!r}")


def ground_grasp(photo_b64: str) -> dict:
    """Ask the VLM for normalized 2D image coordinates (u, v) and yaw of the highlighter."""
    prompt = (
        "Locate the yellow highlighter barrel in this overhead photo.\n"
        "Answer with JSON only, no markdown:\n"
        '{"u": <0..1 left to right>, "v": <0..1 top to bottom>, "yaw_deg": <-90..90>}\n'
        "(u, v) must be the center of the yellow barrel, not the blue cap."
    )
    raw = _strip_fence(ask(prompt, photo_b64))
    data = json.loads(raw)
    return {
        "u": float(np.clip(data["u"], 0.0, 1.0)),
        "v": float(np.clip(data["v"], 0.0, 1.0)),
        "yaw_deg": float(data["yaw_deg"]),
    }


def diagnose_attempt(before_b64: str, after_b64: str, outcome: dict) -> dict:
    """Compare before (with cyan [ + ] reticle) and after photos to diagnose a grasp."""
    prompt = (
        "Image 1 is before the grasp (cyan + is the planned pinch center, cyan line is jaw closing).\n"
        "Image 2 is after the attempt.\n"
        f"Servo telemetry: {json.dumps(outcome)}\n"
        "Answer with JSON only, no markdown:\n"
        '{"succeeded": true or false, "cause": "<short root cause>", "fix": "<short next adjustment>"}'
    )
    raw = _strip_fence(ask_images(prompt, [before_b64, after_b64], max_tokens=220))
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and "succeeded" in data:
            return data
    except json.JSONDecodeError:
        pass
    return {"succeeded": False, "cause": raw or "empty reply", "fix": ""}


def _message_text(message: dict) -> str:
    """Text from a chat message. Content may be missing or a list of parts."""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        return "\n".join(parts).strip()
    return ""


def _strip_fence(text: str) -> str:
    """Drop a markdown fence around a JSON reply."""
    if not text.startswith("```"):
        return text
    body = text.split("\n", 1)
    if len(body) == 1:
        return ""
    return body[1].rsplit("```", 1)[0].strip()


def pose_text(model: mujoco.MjModel, data: mujoco.MjData) -> str:
    """Describe the marker's place on the virtual sheet."""
    paper = data.geom("paper").xpos
    half = model.geom("paper").size
    marker = data.geom("marker").xpos
    nx = (marker[0] - paper[0]) / half[0]
    ny = (marker[1] - paper[1]) / half[1]
    long_axis = data.geom("marker").xmat.reshape(3, 3)[:, 1]
    yaw = float(np.degrees(np.arctan2(long_axis[1], long_axis[0])))
    inside = table.covered(model, data)
    return (
        f"nx={nx:.2f} ny={ny:.2f} long_axis_deg={yaw:.0f} "
        f"whole_marker_inside={str(inside).lower()}"
    )


def load_env(path: Path = paths.ENV) -> None:
    """Load KEY=VALUE lines from a .env file. Existing variables stay."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
