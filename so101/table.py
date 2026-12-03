"""Homography table map: pixels to meters, sheet and marker into MuJoCo."""

from __future__ import annotations

from pathlib import Path

import cv2
import mujoco
import numpy as np

from so101 import paths


def load_calib(path: Path = paths.CALIB) -> np.lib.npyio.NpzFile:
    """Load the table homography from so101.calibrate."""
    if not path.is_file():
        raise FileNotFoundError(f"falta {path}. Corre uv run python -m so101.calibrate")
    return np.load(path)


def pixel_to_xy(homography: np.ndarray, pixels: np.ndarray) -> np.ndarray:
    """Map image pixels (N,2) to robot XY meters on the table."""
    pts = np.asarray(pixels, dtype=np.float64).reshape(1, -1, 2)
    return cv2.perspectiveTransform(pts, homography).reshape(-1, 2)


def xy_to_pixel(homography: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Map robot XY meters (N,2) back to image pixels."""
    pts = np.asarray(xy, dtype=np.float64).reshape(1, -1, 2)
    return cv2.perspectiveTransform(pts, np.linalg.inv(homography)).reshape(-1, 2)


def draw_grasp_reticle(
    frame_bgr: np.ndarray,
    homography: np.ndarray,
    pick_xy: list[float],
    yaw_deg: float,
    pad_fixed_xy: list[float] | None = None,
    pad_jaw_xy: list[float] | None = None,
) -> np.ndarray:
    """Draw the cyan [ + ] jaw-closing reticle at the planned pinch center."""
    out = frame_bgr.copy()
    if pad_fixed_xy is not None and pad_jaw_xy is not None:
        a = np.asarray(pad_fixed_xy, dtype=np.float64)
        b = np.asarray(pad_jaw_xy, dtype=np.float64)
        center = 0.5 * (a + b)
        pts = xy_to_pixel(homography, np.vstack([center, a, b]))
    else:
        center = np.asarray(pick_xy, dtype=np.float64)
        rad = np.deg2rad(yaw_deg)
        closing = np.array([np.cos(rad), np.sin(rad)]) * 0.022
        pts = xy_to_pixel(homography, np.vstack([center, center - closing, center + closing]))
    cx, cy = int(round(pts[0, 0])), int(round(pts[0, 1]))
    p0 = (int(round(pts[1, 0])), int(round(pts[1, 1])))
    p1 = (int(round(pts[2, 0])), int(round(pts[2, 1])))
    cyan = (255, 220, 0)
    cv2.line(out, p0, p1, cyan, 1, cv2.LINE_AA)
    cv2.drawMarker(out, (cx, cy), cyan, cv2.MARKER_CROSS, 12, 2, cv2.LINE_AA)
    cv2.circle(out, p0, 4, cyan, -1, cv2.LINE_AA)
    cv2.circle(out, p1, 4, cyan, -1, cv2.LINE_AA)
    return out


def fit_table_plane(tips: np.ndarray) -> np.ndarray:
    """Fit z(x, y) = a*x + b*y + c to the 4 calibrated corner tips."""
    pts = np.asarray(tips, dtype=np.float64)
    design = np.column_stack([pts[:, 0], pts[:, 1], np.ones(len(pts))])
    coeff, *_ = np.linalg.lstsq(design, pts[:, 2], rcond=None)
    return coeff


def table_z_at(tips: np.ndarray, x: float, y: float) -> float:
    """Evaluate the tilted table plane at (x, y), clamped near the mean corner Z."""
    coeff = fit_table_plane(tips)
    z_mean = float(np.mean(np.asarray(tips, dtype=np.float64)[:, 2]))
    z = float(coeff[0] * x + coeff[1] * y + coeff[2])
    return float(np.clip(z, z_mean - 0.02, z_mean + 0.02))


def put_calibrated(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    frame_bgr: np.ndarray,
    calib: np.lib.npyio.NpzFile | None = None,
) -> dict:
    """Place paper and marker from the fixed-camera calib + one photo."""
    if calib is None:
        calib = load_calib()
    corners = np.asarray(calib["robot_xy"], dtype=np.float64)
    paper_xy = corners.mean(axis=0)
    # Corners order: 0 near-left, 1 near-right, 2 far-right, 3 far-left.
    dir_x = 0.5 * ((corners[3] - corners[0]) + (corners[2] - corners[1]))
    len_x = 0.5 * (
        float(np.linalg.norm(corners[3] - corners[0]))
        + float(np.linalg.norm(corners[2] - corners[1]))
    )
    len_y = 0.5 * (
        float(np.linalg.norm(corners[1] - corners[0]))
        + float(np.linalg.norm(corners[2] - corners[3]))
    )
    sheet_yaw = float(np.arctan2(dir_x[1], dir_x[0]))
    z_table = float(np.mean(calib["tips"][:, 2]))
    model.body("paper").pos[:] = [float(paper_xy[0]), float(paper_xy[1]), z_table]
    model.body("paper").quat[:] = [
        float(np.cos(sheet_yaw / 2.0)),
        0.0,
        0.0,
        float(np.sin(sheet_yaw / 2.0)),
    ]
    # Real table is below z=0. Drop the floor box so the marker is not ejected.
    floor_id = model.geom("floor").id
    half_z = float(model.geom_size[floor_id, 2])
    model.geom_pos[floor_id, 2] = z_table - 0.004 - half_z
    model.geom("paper").size[0] = float(max(0.5 * len_x, 0.04))
    model.geom("paper").size[1] = float(max(0.5 * len_y, 0.04))
    hit = model.geom("paper_hit").id
    model.geom_size[hit, 0] = model.geom("paper").size[0]
    model.geom_size[hit, 1] = model.geom("paper").size[1]
    mujoco.mj_forward(model, data)
    _warn_quad(corners)

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    marker = _marker_rect(hsv)
    (cx, cy), (width, height), _ = marker
    # A highlighter is about 11 cm. A box on only the cap is a few dozen pixels.
    if max(width, height) < 100:
        raise RuntimeError("solo se ve un trozo del marcador; espero a ver el cuerpo entero")
    long_deg = _long_deg(marker)
    theta = np.deg2rad(long_deg)
    extent = 0.5 * max(width, height)
    p0 = np.array([cx - extent * np.cos(theta), cy - extent * np.sin(theta)])
    p1 = np.array([cx + extent * np.cos(theta), cy + extent * np.sin(theta)])
    H = np.asarray(calib["H"], dtype=np.float64)
    xy = pixel_to_xy(H, np.vstack([p0, p1, [cx, cy]]))
    yaw = float(np.arctan2(xy[1, 1] - xy[0, 1], xy[1, 0] - xy[0, 0]))
    yaw = yaw - np.pi / 2.0
    box_xy = pixel_to_xy(H, cv2.boxPoints(marker))
    half_x = 0.5 * float(np.linalg.norm(box_xy[0] - box_xy[1]))
    half_y = 0.5 * float(np.linalg.norm(box_xy[1] - box_xy[2]))
    short_half, long_half = sorted((half_x, half_y))
    model.geom("marker").size[0] = max(0.0135, short_half)
    model.geom("marker").size[1] = max(0.0585, long_half)
    z_plane = fit_table_plane(calib["tips"])
    z = table_z_at(calib["tips"], float(xy[2, 0]), float(xy[2, 1])) + float(
        model.geom("marker").size[2]
    )
    free = model.joint("marker_free").qposadr.item()
    data.qpos[free : free + 7] = [
        float(xy[2, 0]),
        float(xy[2, 1]),
        z,
        np.cos(yaw / 2.0),
        0.0,
        0.0,
        np.sin(yaw / 2.0),
    ]
    dof = model.joint("marker_free").dofadr.item()
    data.qvel[dof : dof + 6] = 0.0
    mujoco.mj_forward(model, data)
    drawn = frame_bgr.copy()
    cv2.drawContours(drawn, [cv2.boxPoints(marker).astype(np.int32)], 0, (0, 0, 255), 2)
    for px, py in calib["pixels"]:
        cv2.circle(drawn, (int(px), int(py)), 5, (0, 255, 0), -1)

    paper_half = [float(model.geom("paper").size[0]), float(model.geom("paper").size[1])]
    marker_corners = marker_corners_xy(model, data)
    return {
        "marker_xy": [float(xy[2, 0]), float(xy[2, 1])],
        "paper_xy": [float(paper_xy[0]), float(paper_xy[1])],
        "paper_half": paper_half,
        "paper_z": z_table,
        "z_plane": z_plane.tolist(),
        "yaw_deg": float(np.degrees(yaw)),
        "pixel_xy": [float(cx), float(cy)],
        "H": H.tolist(),
        "marker_corners": marker_corners,
        "drawn": drawn,
    }


def marker_corners_xy(model: mujoco.MjModel, data: mujoco.MjData) -> list[list[float]]:
    """Four XY corners of the oriented marker box on the table."""
    center = data.geom("marker").xpos
    rotation = data.geom("marker").xmat.reshape(3, 3)
    hx, hy = model.geom("marker").size[:2]
    corners: list[list[float]] = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            corner = center + rotation[:, 0] * hx * sx + rotation[:, 1] * hy * sy
            corners.append([float(corner[0]), float(corner[1])])
    return corners


def covered(model: mujoco.MjModel, data: mujoco.MjData) -> bool:
    """True when the whole marker is lying inside the sheet."""
    paper = data.geom("paper").xpos
    half = model.geom("paper").size[:2]
    center = data.geom("marker").xpos
    if abs(float(center[2] - paper[2])) > 0.03:
        return False
    rotation = data.geom("marker").xmat.reshape(3, 3)
    hx, hy = model.geom("marker").size[:2]
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            corner = center + rotation[:, 0] * hx * sx + rotation[:, 1] * hy * sy
            if abs(corner[0] - paper[0]) >= half[0] or abs(corner[1] - paper[1]) >= half[1]:
                return False
    return True


_quad_warned = False


def _warn_quad(corners: np.ndarray) -> None:
    """The four touched corners have to be a rectangle. A trapezoid warps the marker."""
    global _quad_warned
    if _quad_warned:
        return
    _quad_warned = True
    edges = _quad_edges(corners)
    near, right, far, left = (float(edge) for edge in edges)
    if abs(near - far) <= 0.015 and abs(left - right) <= 0.015:
        return
    cm = " ".join(f"{edge * 100:.1f}" for edge in (near, right, far, left))
    print(
        f"[aviso] la hoja calibrada no es un rectangulo ({cm} cm, cerca derecha lejos izquierda). "
        "Vuelve a tocar las 4 esquinas: uv run python -m so101.calibrate"
    )


def _quad_edges(corners: np.ndarray) -> np.ndarray:
    """Edge lengths for near, right, far, left, in the saved corner order."""
    order = ((0, 1), (1, 2), (2, 3), (3, 0))
    return np.array([float(np.linalg.norm(corners[a] - corners[b])) for a, b in order])


def _marker_rect(hsv: np.ndarray) -> cv2.typing.RotatedRect:
    """Largest yellow body, plus whole blue caps that touch that yellow."""
    hue, sat, val = cv2.split(hsv)
    yellow = ((hue >= 18) & (hue <= 45) & (sat >= 80) & (val >= 150)).astype(np.uint8) * 255
    blue = ((hue >= 90) & (hue <= 140) & (sat >= 90) & (val >= 50)).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    near = cv2.dilate(yellow, kernel, iterations=2)
    blue_contours, _ = cv2.findContours(blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    caps = np.zeros_like(yellow)
    for contour in blue_contours:
        if cv2.contourArea(contour) >= 4000:
            continue
        if np.any(near[contour[:, 0, 1], contour[:, 0, 0]] > 0):
            cv2.drawContours(caps, [contour], 0, 255, -1)
    mask = cv2.morphologyEx(yellow | caps, cv2.MORPH_CLOSE, kernel, iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = [c for c in contours if cv2.contourArea(c) > 400]
    if not contours:
        raise RuntimeError("no veo el marcador amarillo")
    return cv2.minAreaRect(max(contours, key=cv2.contourArea))


def _long_deg(rect: cv2.typing.RotatedRect) -> float:
    """Angle of the long side of a minAreaRect, in degrees."""
    (_, _), (width, height), angle = rect
    return angle if width >= height else angle + 90.0
