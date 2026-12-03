"""MuJoCo load, grasp posture, IK with locked wrist, and cosine joint tracks."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import mujoco
import numpy as np

from so101 import park
from so101 import paths

ARM = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex"]
JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
GRIP = "gripper"
LAM = 0.05
DT = 1.0 / 30.0
MAX_STEP = np.deg2rad(2.0)
SPEED = 0.05
DROP_OFFSET = np.array([0.015, 0.012])
# Follower gripper.pos for the hold. 0 is the calibrated hard stop and crushed the
# highlighter; the MuJoCo jaw still has a 16 mm gap at that stop.
# ponytail: 10 opens about one barrel diameter at the model's close rate.
# Lower it if the marker slips, raise it if the servo still stalls on the plastic.
GRIP_HOLD = 10.0
GRIP_OPEN = 65.0
SEGMENT_NAMES = [
    "reposo → hover",
    "hover → cerca",
    "cerca → agarre",
    "abrir → cerrar",
    "asentar",
    "agarre → hover",
    "hover → crucero",
    "crucero → suelta",
    "cerrar → abrir",
    "suelta → hover",
    "hover → reposo",
]


def load() -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Load the scene with the gripper open."""
    model = mujoco.MjModel.from_xml_path(str(paths.SCENE))
    data = mujoco.MjData(model)
    grip = model.joint(GRIP).qposadr.item()
    data.qpos[grip] = model.jnt_range[model.joint(GRIP).id][1]
    mujoco.mj_forward(model, data)
    return model, data


def make_renderer(model: mujoco.MjModel, width: int = 640, height: int = 480) -> mujoco.Renderer:
    """Offscreen renderer aimed at the scene overhead camera."""
    return mujoco.Renderer(model, height=height, width=width)


_CAM_POSE: tuple[float, np.ndarray, np.ndarray] | None = None


def _calib_cam_pose(model: mujoco.MjModel, cam: int) -> tuple[np.ndarray, np.ndarray] | None:
    """Solve the real overhead camera pose from table_calib.npz via solvePnP."""
    global _CAM_POSE
    if not paths.CALIB.is_file():
        return None
    mtime = paths.CALIB.stat().st_mtime
    if _CAM_POSE is not None and _CAM_POSE[0] == mtime:
        return _CAM_POSE[1], _CAM_POSE[2]
    try:
        calib = np.load(paths.CALIB)
        obj = np.asarray(calib["tips"], dtype=np.float64).reshape(-1, 3)
        img = np.asarray(calib["pixels"], dtype=np.float64).reshape(-1, 2)
        if len(obj) < 4:
            return None
        w, h = 640.0, 480.0
        fovy = float(model.cam_fovy[cam])
        fy = 0.5 * h / np.tan(np.deg2rad(fovy) * 0.5)
        K = np.array([[fy, 0.0, w * 0.5], [0.0, fy, h * 0.5], [0.0, 0.0, 1.0]], dtype=np.float64)
        ok, rvec, tvec = cv2.solvePnP(obj, img, K, None, flags=cv2.SOLVEPNP_IPPE)
        if not ok:
            return None
        r_cw, _ = cv2.Rodrigues(rvec)
        pos = (-r_cw.T @ tvec).ravel()
        if pos[2] < 0.12 or pos[2] > 1.5:
            return None
        # OpenCV (+X right, +Y down, +Z forward) -> MuJoCo (+X right, +Y up, -Z forward).
        r_wc = r_cw.T @ np.diag([1.0, -1.0, -1.0])
        quat = np.zeros(4)
        mujoco.mju_mat2Quat(quat, r_wc.ravel())
        _CAM_POSE = (mtime, pos, quat)
        return pos, quat
    except Exception:
        return None


def _frame_sheet(model: mujoco.MjModel, data: mujoco.MjData) -> None:
    """Match the real overhead camera via solvePnP, or fall back to framing the sheet."""
    cam = model.camera("overhead").id
    solved = _calib_cam_pose(model, cam)
    if solved is not None:
        model.cam_pos[cam] = solved[0]
        model.cam_quat[cam] = solved[1]
        return
    paper = data.geom("paper").xpos
    eye = paper + np.array([0.0, -0.32, 0.42])
    forward = paper - eye
    forward = forward / np.linalg.norm(forward)
    right = np.cross(forward, np.array([0.0, 0.0, 1.0]))
    right = right / np.linalg.norm(right)
    up = np.cross(right, forward)
    rot = np.column_stack([right, up, -forward])
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, rot.ravel())
    model.cam_pos[cam] = eye
    model.cam_quat[cam] = quat


def render_jpeg(renderer: mujoco.Renderer, data: mujoco.MjData) -> str:
    """JPEG base64 of the current sim pose, framed on the sheet."""
    _frame_sheet(renderer.model, data)
    mujoco.mj_forward(renderer.model, data)
    renderer.update_scene(data, camera="overhead")
    rgb = renderer.render()
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
    if not ok:
        raise RuntimeError("no se pudo renderizar MuJoCo")
    import base64

    return base64.standard_b64encode(buf.tobytes()).decode("ascii")


def arm_indices(model: mujoco.MjModel) -> tuple[np.ndarray, np.ndarray, int]:
    """qpos addresses, dof addresses, and gripperframe site id for the arm."""
    arm_q = np.array([model.joint(name).qposadr.item() for name in ARM])
    arm_dof = np.array([model.joint(name).dofadr.item() for name in ARM])
    return arm_q, arm_dof, model.site("gripperframe").id


def _parked_qpos(model: mujoco.MjModel, data: mujoco.MjData) -> np.ndarray:
    """Joint state of the parked pose, leaving the marker where it is."""
    saved = data.qpos.copy()
    apply_action(model, data, {f"{name}.pos": float(park.REST[name]) for name in JOINTS})
    parked = data.qpos.copy()
    data.qpos[:] = saved
    mujoco.mj_forward(model, data)
    return parked


def posture(model: mujoco.MjModel, data: mujoco.MjData) -> None:
    """Pose the arm for a vertical pinch on the mapped marker."""
    grip = model.joint("gripper")
    data.qpos[grip.qposadr.item()] = model.jnt_range[grip.id][1]
    mujoco.mj_forward(model, data)
    short = data.geom("marker").xmat.reshape(3, 3)[:, 0].copy()
    short[2] = 0.0
    short /= np.linalg.norm(short)
    marker = data.geom("marker").xpos.copy()
    if _from_teleop(model, data, marker, short):
        return
    _from_grid(model, data, marker, short)


def reach(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    goal: np.ndarray,
    pitch_world: float,
    tol: float = 0.012,
) -> bool:
    """Move the arm to a point while keeping constant world pitch (lift + elbow + wrist_flex)."""
    arm_q, arm_dof, site = arm_indices(model)
    arm_j = np.array([model.joint(name).id for name in ARM[:3]])
    wf_low, wf_high = model.jnt_range[model.joint("wrist_flex").id]
    for _ in range(900):
        error = goal - data.site_xpos[site]
        if float(np.linalg.norm(error)) < tol:
            return True
        jacp = np.zeros((3, model.nv))
        mujoco.mj_jacSite(model, data, jacp, None, site)
        jacobian = jacp[:, arm_dof[:3]]
        step = np.clip(error, -SPEED, SPEED)
        dq = jacobian.T @ np.linalg.solve(jacobian @ jacobian.T + (LAM**2) * np.eye(3), step)
        q = data.qpos[arm_q[:3]] + np.clip(dq * DT, -MAX_STEP, MAX_STEP)
        low, high = model.jnt_range[arm_j].T
        q = np.clip(q, low, high)
        data.qpos[arm_q[:3]] = q
        data.qpos[arm_q[3]] = float(np.clip(pitch_world - q[1] - q[2], wf_low, wf_high))
        mujoco.mj_forward(model, data)
    return False


def track(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    z_plane: list[float] | None = None,
) -> tuple[list[dict[str, float]], dict]:
    """Solve key postures and connect them with cosine-eased joint trajectories.

    Returns the action frames and a plan dict with goals for the live viewer.
    """
    frames: list[dict[str, float]] = []
    # Start and finish at the parked pose, not wherever the arm was left.
    q_rest = _parked_qpos(model, data)

    posture(model, data)
    lift = float(data.qpos[model.joint("shoulder_lift").qposadr.item()])
    elbow = float(data.qpos[model.joint("elbow_flex").qposadr.item()])
    flex = float(data.qpos[model.joint("wrist_flex").qposadr.item()])
    pitch_world = lift + elbow + flex
    roll_i = model.joint("wrist_roll").qposadr.item()
    roll = float(data.qpos[roll_i])
    grip_j = model.joint("gripper")
    grip_i = grip_j.qposadr.item()
    closed = _hold_qpos(model)
    opened = _open_qpos(model)

    tip = data.site("gripperframe").xpos.copy()
    saved_grip = float(data.qpos[grip_i])
    data.qpos[grip_i] = closed
    mujoco.mj_forward(model, data)
    pad_fixed_pos = data.geom("pad_fixed").xpos.copy()
    pad_fixed_xy = [float(pad_fixed_pos[0]), float(pad_fixed_pos[1])]
    pad_jaw_xy = [float(data.geom("pad_jaw").xpos[0]), float(data.geom("pad_jaw").xpos[1])]
    # pad_fixed sits slightly above gripperframe; compensate so pad_fixed hits z_table + 4 mm.
    pad_z_offset = float(pad_fixed_pos[2] - tip[2])
    data.qpos[grip_i] = saved_grip
    mujoco.mj_forward(model, data)

    paper = data.geom("paper").xpos.copy()
    pick_xy = tip[:2].copy()
    drop_xy = paper[:2] + DROP_OFFSET
    pick_base_z = _plane_z(pick_xy, float(paper[2]), z_plane)
    place_base_z = _plane_z(drop_xy, float(paper[2]), z_plane)
    pick_z = pick_base_z + 0.004 - pad_z_offset
    cruise_z = max(pick_base_z, place_base_z) + 0.06
    place_z = place_base_z + 0.006 - pad_z_offset

    goals = {
        "pick_xy": [float(pick_xy[0]), float(pick_xy[1])],
        "pad_fixed_xy": pad_fixed_xy,
        "pad_jaw_xy": pad_jaw_xy,
        "drop_xy": [float(drop_xy[0]), float(drop_xy[1])],
        "drop_offset": DROP_OFFSET.tolist(),
        "pick_z": pick_z,
        "cruise_z": cruise_z,
        "place_z": place_z,
        "flex_rad": flex,
        "pitch_world_rad": pitch_world,
        "roll_rad": roll,
        "lam": LAM,
    }

    q_hover_pick_open = _solve_point(
        model, data, np.array([pick_xy[0], pick_xy[1], pick_z + 0.05]), pitch_world, roll, opened
    )
    q_above_open = _solve_point(
        model, data, np.array([pick_xy[0], pick_xy[1], pick_z + 0.02]), pitch_world, roll, opened
    )
    q_pick_open = _solve_point(
        model, data, np.array([pick_xy[0], pick_xy[1], pick_z]), pitch_world, roll, opened
    )
    q_pick_closed = q_pick_open.copy()
    q_pick_closed[grip_i] = closed
    q_hover_pick_closed = q_hover_pick_open.copy()
    q_hover_pick_closed[grip_i] = closed

    data.qpos[:] = q_hover_pick_closed
    mujoco.mj_forward(model, data)
    for t in np.linspace(0.0, 1.0, 8):
        step_xy = pick_xy + (drop_xy - pick_xy) * float(t)
        q_hover_place_closed = _solve_point(
            model, data, np.array([step_xy[0], step_xy[1], cruise_z]), pitch_world, roll, closed
        )
    q_place_closed = _solve_point(
        model, data, np.array([drop_xy[0], drop_xy[1], place_z]), pitch_world, roll, closed
    )
    q_place_open = q_place_closed.copy()
    q_place_open[grip_i] = opened
    q_hover_place_open = q_hover_place_closed.copy()
    q_hover_place_open[grip_i] = opened

    segments = [
        (q_rest, q_hover_pick_open, 1.6, SEGMENT_NAMES[0]),
        (q_hover_pick_open, q_above_open, 0.8, SEGMENT_NAMES[1]),
        (q_above_open, q_pick_open, 1.4, SEGMENT_NAMES[2]),
        (q_pick_open, q_pick_closed, 1.6, SEGMENT_NAMES[3]),
        (q_pick_closed, q_pick_closed, 0.5, SEGMENT_NAMES[4]),
        (q_pick_closed, q_hover_pick_closed, 1.5, SEGMENT_NAMES[5]),
        (q_hover_pick_closed, q_hover_place_closed, 1.4, SEGMENT_NAMES[6]),
        (q_hover_place_closed, q_place_closed, 1.2, SEGMENT_NAMES[7]),
        (q_place_closed, q_place_open, 0.6, SEGMENT_NAMES[8]),
        (q_place_open, q_hover_place_open, 0.9, SEGMENT_NAMES[9]),
        (q_hover_place_open, q_rest, 1.6, SEGMENT_NAMES[10]),
    ]
    segment_spans: list[dict] = []
    for start_q, end_q, seconds, name in segments:
        start_i = len(frames)
        _ease(model, data, start_q, end_q, seconds, frames)
        segment_spans.append({"name": name, "start": start_i, "end": len(frames) - 1, "seconds": seconds})
    goals["segments"] = segment_spans
    return frames, goals


_PROFILE_CACHE: tuple[float, dict] | None = None


def _load_profile() -> dict:
    """Load data/robot_profile.json when present, cached by mtime."""
    global _PROFILE_CACHE
    if not paths.PROFILE.is_file():
        return {}
    mtime = paths.PROFILE.stat().st_mtime
    if _PROFILE_CACHE is not None and _PROFILE_CACHE[0] == mtime:
        return _PROFILE_CACHE[1]
    data = json.loads(paths.PROFILE.read_text(encoding="utf-8"))
    _PROFILE_CACHE = (mtime, data)
    return data


def arm_offsets() -> dict[str, float]:
    """Per-joint degree offsets from data/robot_profile.json (0.0 when uncalibrated)."""
    saved = _load_profile().get("joint_offsets_deg") or {}
    return {name: float(saved.get(name, 0.0)) for name in JOINTS[:-1]}


def action_dict(model: mujoco.MjModel, data: mujoco.MjData) -> dict[str, float]:
    """Joint targets in the units the follower expects: degrees, gripper 0 to 100."""
    offsets = arm_offsets()
    out = {
        f"{name}.pos": float(np.rad2deg(data.qpos[model.joint(name).qposadr.item()]) - offsets[name])
        for name in JOINTS[:-1]
    }
    low, high = model.jnt_range[model.joint("gripper").id]
    grip = float(data.qpos[model.joint("gripper").qposadr.item()])
    out["gripper.pos"] = float(np.clip((grip - low) / (high - low), 0.0, 1.0) * 100.0)
    return out


def apply_action(model: mujoco.MjModel, data: mujoco.MjData, action: dict[str, float]) -> None:
    """Write follower-style degrees into qpos and forward kinematics."""
    offsets = arm_offsets()
    for name in JOINTS[:-1]:
        urdf = float(action[f"{name}.pos"]) + offsets[name]
        data.qpos[model.joint(name).qposadr.item()] = np.deg2rad(urdf)
    low, high = model.jnt_range[model.joint("gripper").id]
    data.qpos[model.joint("gripper").qposadr.item()] = low + float(action["gripper.pos"]) / 100.0 * (
        high - low
    )
    mujoco.mj_forward(model, data)


# Relative pose of the marker in the gripper frame while the fingers are shut.
# Playback never steps contact, so the free joint would stay where the photo put it.
_held: tuple[np.ndarray, np.ndarray] | None = None


def follow_grasp(model: mujoco.MjModel, data: mujoco.MjData) -> None:
    """Carry the marker with the gripper while it is closed, and leave it on release."""
    global _held
    grip_j = model.joint("gripper")
    low, high = model.jnt_range[grip_j.id]
    # Stay free while the fingers creep onto the barrel, then carry once they hold.
    closed = (data.qpos[grip_j.qposadr.item()] - low) / max(high - low, 1e-6) < (GRIP_HOLD + 4.0) / 100.0
    if not closed:
        _held = None
        return
    site = data.site("gripperframe")
    grip_pos = site.xpos.copy()
    grip_rot = site.xmat.reshape(3, 3).copy()
    if _held is None:
        marker_pos = data.geom("marker").xpos.copy()
        marker_rot = data.geom("marker").xmat.reshape(3, 3).copy()
        _held = (grip_rot.T @ (marker_pos - grip_pos), grip_rot.T @ marker_rot)
        return
    rel_pos, rel_rot = _held
    pos = grip_pos + grip_rot @ rel_pos
    rot = grip_rot @ rel_rot
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, rot.ravel())
    free = model.joint("marker_free").qposadr.item()
    data.qpos[free : free + 7] = [float(pos[0]), float(pos[1]), float(pos[2]), *quat]
    mujoco.mj_forward(model, data)


def verify_in_physics(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    frames: list[dict[str, float]],
    plan: dict,
) -> dict:
    """Step real MuJoCo contact physics (mj_step) through the lift to verify grasp."""
    sim = mujoco.MjData(model)
    sim.qpos[:] = data.qpos
    sim.qvel[:] = 0.0
    if frames:
        apply_action(model, sim, frames[0])
    mujoco.mj_forward(model, sim)

    start_z = float(sim.geom("marker").xpos[2])
    end_i = len(frames)
    for seg in plan.get("segments") or []:
        if seg["name"] == "agarre → hover":
            end_i = min(len(frames), int(seg["end"]) + 1)
            break

    offsets = arm_offsets()
    grip_low, grip_high = model.jnt_range[model.joint("gripper").id]
    act_ids = [model.actuator(name).id for name in JOINTS]
    substeps = max(1, int(round(DT / float(model.opt.timestep))))

    max_z = start_z
    for action in frames[:end_i]:
        for name, act_id in zip(JOINTS[:-1], act_ids[:-1]):
            sim.ctrl[act_id] = np.deg2rad(float(action[f"{name}.pos"]) + offsets[name])
        sim.ctrl[act_ids[-1]] = grip_low + float(action["gripper.pos"]) / 100.0 * (
            grip_high - grip_low
        )
        for _ in range(substeps):
            mujoco.mj_step(model, sim)
        z = float(sim.geom("marker").xpos[2])
        if z > max_z:
            max_z = z

    lift_m = max_z - start_z
    pos = sim.geom("marker").xpos
    return {
        "lifted": lift_m > 0.02,
        "lift_m": round(lift_m, 4),
        "final_xy": [float(pos[0]), float(pos[1])],
    }


def marker_xy(model: mujoco.MjModel, data: mujoco.MjData) -> list[float]:
    """Current marker center XY in meters."""
    center = data.geom("marker").xpos
    return [float(center[0]), float(center[1])]


def tip_xy(model: mujoco.MjModel, data: mujoco.MjData) -> list[float]:
    """Current gripperframe XY in meters."""
    tip = data.site("gripperframe").xpos
    return [float(tip[0]), float(tip[1])]


def _plane_z(xy: np.ndarray, fallback_z: float, z_plane: list[float] | None) -> float:
    """Evaluate tilted table plane z(x, y) = a*x + b*y + c when available."""
    if not z_plane or len(z_plane) != 3:
        return fallback_z
    z = float(z_plane[0] * xy[0] + z_plane[1] * xy[1] + z_plane[2])
    return float(np.clip(z, fallback_z - 0.02, fallback_z + 0.02))


def _solve_point(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    goal: np.ndarray,
    flex: float,
    roll: float,
    grip: float,
) -> np.ndarray:
    """Solve arm joints for a Cartesian tip goal with wrist flex and roll locked."""
    reach(model, data, goal, flex, tol=0.002)
    data.qpos[model.joint("wrist_roll").qposadr.item()] = roll
    data.qpos[model.joint("gripper").qposadr.item()] = grip
    mujoco.mj_forward(model, data)
    return data.qpos.copy()


def _ease(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    start_q: np.ndarray,
    end_q: np.ndarray,
    seconds: float,
    frames: list[dict[str, float]],
) -> None:
    """Cosine-interpolate all joints together so velocity starts and ends at zero."""
    steps = max(2, int(round(seconds / DT)))
    for t in np.linspace(0.0, 1.0, steps):
        s = 0.5 - 0.5 * float(np.cos(np.pi * float(t)))
        data.qpos[:] = start_q + (end_q - start_q) * s
        mujoco.mj_forward(model, data)
        frames.append(action_dict(model, data))


def _from_teleop(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    marker: np.ndarray,
    short: np.ndarray,
) -> bool:
    """Seed joints from the leader save, keep world pitch vertical, and center pads per roll."""
    pose = _load_pose(paths.GRASP_POSE)
    if pose is None or "wrist_roll" not in pose:
        return False
    _apply_pose(model, data, pose)
    pitch_world = (
        float(data.qpos[model.joint("shoulder_lift").qposadr.item()])
        + float(data.qpos[model.joint("elbow_flex").qposadr.item()])
        + float(data.qpos[model.joint("wrist_flex").qposadr.item()])
    )
    if not reach(model, data, marker + np.array([0.0, 0.0, 0.01]), pitch_world, tol=0.004):
        return False
    coarse = data.qpos.copy()
    roll_i = model.joint("wrist_roll").qposadr.item()
    low, high = model.jnt_range[model.joint("wrist_roll").id]
    low_deg, high_deg = float(np.rad2deg(low)), float(np.rad2deg(high))
    seed_deg = float(pose["wrist_roll"])

    picks: list[tuple[float, float, np.ndarray]] = []
    for roll_deg in range(-180, 181, 10):
        actual = float(np.clip(roll_deg, low_deg, high_deg))
        delta = _roll_delta(seed_deg, actual)
        if abs(delta) > 70.0:
            continue
        data.qpos[:] = coarse
        data.qpos[roll_i] = float(np.deg2rad(actual))
        mujoco.mj_forward(model, data)
        # Center the closed-pad midpoint on the marker AFTER setting wrist_roll.
        goal = marker.copy()
        goal[:2] -= _pad_center_offset(model, data)
        if not reach(model, data, goal, pitch_world, tol=0.002):
            continue
        score = _pad_score(model, data, marker, short)
        if score >= 0.7:
            picks.append((abs(delta), -score, data.qpos.copy()))
    if not picks:
        return False
    picks.sort(key=lambda item: (item[0], item[1]))
    data.qpos[:] = picks[0][2]
    data.qvel[:] = 0.0
    data.qpos[model.joint("gripper").qposadr.item()] = model.jnt_range[model.joint("gripper").id][1]
    mujoco.mj_forward(model, data)
    return True


def _from_grid(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    marker: np.ndarray,
    short: np.ndarray,
) -> None:
    """Grid flex and roll when no teleop seed is available."""
    saved = data.qpos.copy()
    roll = model.joint("wrist_roll").qposadr.item()
    low, high = model.jnt_range[model.joint("wrist_roll").id]
    low_deg, high_deg = float(np.rad2deg(low)), float(np.rad2deg(high))
    flex_i = model.joint("wrist_flex").qposadr.item()
    pose = _load_pose(paths.GRASP_POSE)
    seed_roll = float(pose["wrist_roll"]) if pose and "wrist_roll" in pose else None
    picks: list[tuple[float, float, np.ndarray]] = []
    for flex_deg in range(-80, 81, 10):
        flex = float(np.clip(np.deg2rad(flex_deg), -np.deg2rad(85.9), np.deg2rad(85.9)))
        for height in (0.0, 0.02):
            data.qpos[:] = saved
            data.qvel[:] = 0.0
            data.qpos[flex_i] = flex
            mujoco.mj_forward(model, data)
            if not reach(model, data, marker + np.array([0.0, 0.0, height]), flex):
                continue
            arrived = data.qpos.copy()
            for roll_deg in range(-150, 151, 15):
                actual = float(np.clip(roll_deg, low_deg, high_deg))
                delta = _roll_delta(seed_roll, actual)
                if seed_roll is not None and abs(delta) > 70.0:
                    continue
                data.qpos[:] = arrived
                data.qpos[roll] = float(np.deg2rad(actual))
                mujoco.mj_forward(model, data)
                open_pose = data.qpos.copy()
                score = _pad_score(model, data, marker, short)
                if score >= 0.7:
                    picks.append((abs(delta), -score, open_pose))
    if not picks:
        raise RuntimeError("la pinza no puede cruzar el marcador")
    picks.sort(key=lambda item: (item[0], item[1]))
    data.qpos[:] = picks[0][2]
    data.qvel[:] = 0.0
    mujoco.mj_forward(model, data)


def _pad_center_offset(model: mujoco.MjModel, data: mujoco.MjData) -> np.ndarray:
    """XY vector from gripperframe to the closed-pad midpoint, in meters."""
    grip = model.joint("gripper").qposadr.item()
    saved = float(data.qpos[grip])
    data.qpos[grip] = _hold_qpos(model)
    mujoco.mj_forward(model, data)
    mid = 0.5 * (data.geom("pad_fixed").xpos + data.geom("pad_jaw").xpos)
    tip = data.site("gripperframe").xpos
    offset = (mid - tip)[:2].copy()
    data.qpos[grip] = saved
    mujoco.mj_forward(model, data)
    return offset


def _grip_qpos(model: mujoco.MjModel, follower_pos: float) -> float:
    """Gripper joint angle for a follower command in 0 to 100."""
    low, high = model.jnt_range[model.joint("gripper").id]
    pos = float(np.clip(follower_pos, 0.0, 100.0))
    return float(low + pos / 100.0 * (high - low))


def _hold_qpos(model: mujoco.MjModel) -> float:
    """Jaw angle for a light hold, using measured gripper_hold from robot_profile.json."""
    hold = float(_load_profile().get("gripper_hold", GRIP_HOLD))
    return _grip_qpos(model, hold)


def _open_qpos(model: mujoco.MjModel) -> float:
    """Jaw angle for clear approach, using gripper_open from robot_profile.json."""
    open_pos = float(_load_profile().get("gripper_open", GRIP_OPEN))
    return _grip_qpos(model, open_pos)


def _roll_delta(seed_deg: float | None, roll_deg: float) -> float:
    """Degree travel from the taught roll. The joint cannot wrap past its stops."""
    if seed_deg is None:
        return 0.0
    return roll_deg - seed_deg


def _best_roll(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    arrived: np.ndarray,
    marker: np.ndarray,
    short: np.ndarray,
    seed_deg: float,
) -> np.ndarray | None:
    """Best open pose within 70° of the taught wrist roll."""
    roll = model.joint("wrist_roll").qposadr.item()
    low, high = model.jnt_range[model.joint("wrist_roll").id]
    low_deg, high_deg = float(np.rad2deg(low)), float(np.rad2deg(high))
    picks: list[tuple[float, float, np.ndarray]] = []
    for roll_deg in range(-180, 181, 10):
        actual = float(np.clip(roll_deg, low_deg, high_deg))
        delta = _roll_delta(seed_deg, actual)
        if abs(delta) > 70.0:
            continue
        data.qpos[:] = arrived
        data.qpos[roll] = float(np.deg2rad(actual))
        mujoco.mj_forward(model, data)
        score = _pad_score(model, data, marker, short)
        if score >= 0.7:
            picks.append((abs(delta), -score, data.qpos.copy()))
    if not picks:
        return None
    picks.sort(key=lambda item: (item[0], item[1]))
    return picks[0][2]


def _load_pose(path: Path) -> dict[str, float] | None:
    """Joint degrees from teleop, or None if the file is missing."""
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _apply_pose(model: mujoco.MjModel, data: mujoco.MjData, pose: dict[str, float]) -> None:
    """Write teleop degrees into qpos; gripper stays open for the approach."""
    for name, deg in pose.items():
        joint = model.joint(name)
        if name == "gripper":
            data.qpos[joint.qposadr.item()] = model.jnt_range[joint.id][1]
        else:
            data.qpos[joint.qposadr.item()] = float(np.deg2rad(float(deg) + arm_offsets().get(name, 0.0)))
    data.qvel[:] = 0.0
    mujoco.mj_forward(model, data)


def _pad_score(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    marker: np.ndarray,
    short: np.ndarray,
) -> float:
    """1 when the closed pads meet on the marker and squeeze its narrow side."""
    grip = model.joint("gripper").qposadr.item()
    saved = float(data.qpos[grip])
    data.qpos[grip] = model.jnt_range[model.joint("gripper").id][0]
    mujoco.mj_forward(model, data)
    fixed = data.geom("pad_fixed").xpos.copy()
    jaw = data.geom("pad_jaw").xpos.copy()
    data.qpos[grip] = saved
    mujoco.mj_forward(model, data)
    table_z = float(marker[2] - model.geom("marker").size[2])
    if fixed[2] < table_z - 0.004 or jaw[2] < table_z - 0.004:
        return 0.0
    limit = float(model.geom("marker").size[0]) + 0.025
    if float(np.linalg.norm(0.5 * (fixed + jaw) - marker)) > limit:
        return 0.0
    span = jaw - fixed
    span[2] = 0.0
    span /= np.linalg.norm(span)
    return abs(float(span @ short))
