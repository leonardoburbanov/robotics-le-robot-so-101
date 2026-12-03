"""Watch the sheet and smoothly return the marker whenever it is moved outside."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

import cv2
import mujoco
import numpy as np

from so101 import live
from so101 import motion
from so101 import park
from so101 import paths
from so101 import see
from so101 import table

PORT = "COM4"
ROBOT_ID = "follower"
SERVO_ACCEL = 80
POLL_SECONDS = 3.0
# Closed-loop gripper contact thresholds in follower 0..100 units.
GRIP_CONTACT_LAG = 4.0
GRIP_RELIEF = 1.5
GRIP_AIR_LIMIT = 3.0
GRIP_PINCH_ZONE = 32.0
GRIP_STALL_STEP = 0.35
HOLD_SEGMENTS = {
    "abrir → cerrar",
    "asentar",
    "agarre → hover",
    "hover → crucero",
    "crucero → suelta",
}
STAGES = ["foto", "homografia", "dentro", "frase", "postura", "trayectoria", "servos"]


def main(stop: threading.Event | None = None) -> None:
    """Watch the sheet every few seconds and smoothly return the marker when outside.

    The CLI waits for Enter. The web panel passes stop, which ends the loop between cycles.
    """
    demo = "--demo" in sys.argv
    live.start()
    interactive = stop is None
    stop = stop or threading.Event()
    if demo:
        _run_demo()
        return

    see.load_env()
    if not os.environ.get("OPENROUTER_API_KEY"):
        raise SystemExit("Falta OPENROUTER_API_KEY en .env.")
    park.require_serial(PORT)
    try:
        from lerobot.robots.so101_follower import SO101Follower, SO101FollowerConfig
    except ImportError:
        from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig

    model, data = motion.load()
    renderer = motion.make_renderer(model)
    cam = see.open_cam()
    robot = SO101Follower(
        SO101FollowerConfig(
            port=PORT,
            id=ROBOT_ID,
            disable_torque_on_disconnect=False,
            position_p_coefficient=24,
        )
    )
    robot.connect()
    _smooth_servos(robot)
    try:
        if interactive:
            input("Vigilando la hoja (Enter inicia, Ctrl+C detiene)... ")
        print("yendo a reposo")
        live.publish({"stage": "servos", "message": "yendo a reposo", "stages": STAGES})
        _go_rest(robot, model, data, renderer)
        while not stop.is_set():
            _pose_sim(model, data, robot.get_observation())
            live.publish({"stage": "foto", "message": "tomando foto", "stages": STAGES})
            frame = see.latest_frame(cam)
            try:
                layout = table.put_calibrated(model, data, frame)
            except RuntimeError as error:
                live.publish(
                    {
                        "stage": "foto",
                        "message": str(error),
                        "photo_jpeg": see.jpeg_b64(frame),
                        "sim_jpeg": motion.render_jpeg(renderer, data),
                        "stages": STAGES,
                    }
                )
                print(f"[esperando] {error}")
                time.sleep(POLL_SECONDS)
                continue

            sim_jpeg = motion.render_jpeg(renderer, data)
            live.publish(
                {
                    "stage": "homografia",
                    "message": "mapa listo",
                    "photo_jpeg": see.jpeg_b64(layout["drawn"]),
                    "sim_jpeg": sim_jpeg,
                    "marker_xy": layout["marker_xy"],
                    "paper_xy": layout["paper_xy"],
                    "paper_half": layout["paper_half"],
                    "yaw_deg": layout["yaw_deg"],
                    "pixel_xy": layout["pixel_xy"],
                    "H": layout["H"],
                    "marker_corners": layout["marker_corners"],
                    "tip_xy": motion.tip_xy(model, data),
                }
            )

            inside = table.covered(model, data)
            live.publish(
                {
                    "stage": "dentro",
                    "inside": inside,
                    "message": "dentro" if inside else "fuera",
                    "marker_corners": layout["marker_corners"],
                }
            )
            if inside:
                print("[ok] Marcador dentro de la hoja.")
                time.sleep(POLL_SECONDS)
                continue

            context = see.pose_text(model, data)
            live.publish({"stage": "frase", "message": "preguntando al modelo", "map": context})
            try:
                choice = see.decide(see.jpeg_b64(frame), context)
            except RuntimeError as exc:
                print(f"[aviso] {exc}")
                live.publish({"stage": "frase", "message": str(exc), "map": context})
                time.sleep(POLL_SECONDS)
                continue
            print(
                json.dumps(
                    {
                        "marker_xy": layout["marker_xy"],
                        "paper_xy": layout["paper_xy"],
                        "yaw_deg": layout["yaw_deg"],
                        "map": context,
                        **choice,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            live.publish(
                {
                    "stage": "frase",
                    "choice": choice,
                    "map": context,
                    "message": choice.get("task", ""),
                }
            )
            if choice["task"] != see.PUT_INSIDE:
                time.sleep(POLL_SECONDS)
                continue

            obs = robot.get_observation()
            live.publish({"stage": "postura", "message": "resolviendo trayectoria"})
            frames, plan = motion.track(model, data, z_plane=layout.get("z_plane"))
            phys = motion.verify_in_physics(model, data, frames, plan)
            print(f"[fisica] lift={phys['lift_m'] * 100:.1f} cm lifted={phys['lifted']}")
            H_mat = np.asarray(layout["H"], dtype=np.float64)
            layout["drawn"] = table.draw_grasp_reticle(
                layout["drawn"],
                H_mat,
                plan["pick_xy"],
                layout["yaw_deg"],
                pad_fixed_xy=plan.get("pad_fixed_xy"),
                pad_jaw_xy=plan.get("pad_jaw_xy"),
            )
            sim_jpeg = motion.render_jpeg(renderer, data)
            live.publish(
                {
                    "stage": "trayectoria",
                    "plan": plan,
                    "physics": phys,
                    "n_frames": len(frames),
                    "seconds": round(len(frames) * motion.DT, 1),
                    "photo_jpeg": see.jpeg_b64(layout["drawn"]),
                    "sim_jpeg": sim_jpeg,
                    "message": f"{len(frames)} frames (sim lift {phys['lift_m'] * 100:.1f} cm)",
                }
            )
            trial = _save_trial(layout, choice, frames, phys)
            print(f"ejecutando ({len(frames)} frames, {len(frames) * motion.DT:.1f}s) -> {trial.name}")
            live.publish({"stage": "servos", "message": "mezclando desde pose actual", "trial": trial.name})
            _blend(robot, obs, frames[0], model, data, renderer, plan)
            play_info = _play(
                robot, frames, model, data, renderer, plan, cam=cam, H=H_mat, trial=trial, stop=stop
            )
            after_frame = see.latest_frame(cam)
            _save_outcome(trial, after_frame, play_info, phys)
            live.publish({"stage": "foto", "message": "ciclo listo", "s": 1.0})
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        print("\nDetenido.")
        live.publish({"stage": "idle", "message": "detenido"})
    finally:
        cam.disconnect()
        robot.disconnect()
        live.publish({"stage": "idle", "message": "monitoreo detenido"})


def _run_demo() -> None:
    """Replay the newest trial into the live viewer without camera or servos."""
    trial = _newest_trial()
    if trial is None:
        raise SystemExit(f"no hay ensayos en {paths.TRIALS}")
    meta = json.loads((trial / "meta.json").read_text(encoding="utf-8"))
    joints = np.load(trial / "joints.npz")
    names = [str(n) for n in joints["names"]]
    rows = joints["joints"]
    frame_path = trial / "frame.jpg"
    photo_b64 = ""
    model, data = motion.load()
    renderer = motion.make_renderer(model)
    if frame_path.is_file():
        photo = cv2.imread(str(frame_path))
        photo_b64 = see.jpeg_b64(photo)
        table.put_calibrated(model, data, photo)

    plan = {
        "pick_xy": meta.get("marker_xy", [0.2, 0.0]),
        "drop_xy": [
            float(meta.get("paper_xy", [0.28, 0.0])[0]) + 0.015,
            float(meta.get("paper_xy", [0.28, 0.0])[1]) + 0.012,
        ],
        "drop_offset": motion.DROP_OFFSET.tolist(),
        "segments": [],
    }
    live.publish(
        {
            "stage": "trayectoria",
            "message": f"demo {trial.name}",
            "photo_jpeg": photo_b64,
            "marker_xy": meta.get("marker_xy"),
            "paper_xy": meta.get("paper_xy"),
            "paper_half": [0.105, 0.075],
            "yaw_deg": meta.get("yaw_deg"),
            "plan": plan,
            "n_frames": int(rows.shape[0]),
            "seconds": meta.get("seconds"),
            "stages": STAGES,
            "demo": True,
        }
    )
    print(f"demo {trial.name}: {rows.shape[0]} frames")
    try:
        for i, row in enumerate(rows):
            started = time.perf_counter()
            action = {name: float(row[j]) for j, name in enumerate(names)}
            motion.apply_action(model, data, action)
            motion.follow_grasp(model, data)
            s = 0.5 - 0.5 * float(np.cos(np.pi * (i / max(1, rows.shape[0] - 1))))
            event = {
                "stage": "servos",
                "frame_i": i,
                "n_frames": int(rows.shape[0]),
                "s": s,
                "joints": action,
                "tip_xy": motion.tip_xy(model, data),
                "marker_xy": motion.marker_xy(model, data),
                "message": f"frame {i + 1}/{rows.shape[0]}",
            }
            # Render when there is budget left in the 1/30 s slot.
            if time.perf_counter() - started < motion.DT * 0.55:
                event["sim_jpeg"] = motion.render_jpeg(renderer, data)
            live.publish(event)
            delay = motion.DT - (time.perf_counter() - started)
            if delay > 0:
                time.sleep(delay)
        live.publish({"stage": "idle", "message": "demo listo", "s": 1.0})
        print("demo listo. Ctrl+C cierra.")
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nDetenido.")
        live.publish({"stage": "idle", "message": "detenido"})


def _newest_trial() -> Path | None:
    """Return the newest trial folder, or None."""
    if not paths.TRIALS.is_dir():
        return None
    folders = sorted(paths.TRIALS.iterdir(), reverse=True)
    for folder in folders:
        if folder.is_dir() and (folder / "joints.npz").is_file():
            return folder
    return None


def _pose_sim(model, data, obs: dict) -> None:
    """Match MuJoCo to the follower's current joint readings."""
    motion.apply_action(
        model,
        data,
        {f"{name}.pos": float(obs[f"{name}.pos"]) for name in motion.JOINTS},
    )


def _smooth_servos(robot) -> None:
    """Lower STS3215 hardware acceleration from 254 (step snap) to a gentle ramp."""
    for motor in robot.bus.motors:
        if robot.bus._has_register(motor, "Acceleration"):
            robot.bus.write("Acceleration", motor, SERVO_ACCEL)


def _go_rest(robot, model, data, renderer) -> None:
    """Move the follower from wherever it was left to the parked pose."""
    goal = {f"{name}.pos": float(park.REST[name]) for name in park.JOINTS}
    _blend(robot, robot.get_observation(), goal, model, data, renderer, {})


def _blend(robot, obs: dict, first: dict[str, float], model, data, renderer, plan: dict) -> None:
    """Cosine-ease from the current follower pose to the first trajectory frame."""
    start = {key: float(obs[key]) for key in first}
    diff = max(abs(first[key] - start[key]) for key in first)
    steps = max(2, int(round(max(diff / 45.0, 0.4) / motion.DT)))
    for i, t in enumerate(np.linspace(0.0, 1.0, steps)):
        started = time.perf_counter()
        s = 0.5 - 0.5 * float(np.cos(np.pi * float(t)))
        action = {key: start[key] + (first[key] - start[key]) * s for key in first}
        robot.send_action(action)
        motion.apply_action(model, data, action)
        event = {
            "stage": "servos",
            "segment": "blend",
            "s": s,
            "joints": action,
            "tip_xy": motion.tip_xy(model, data),
            "plan": plan,
            "message": f"blend {i + 1}/{steps}",
        }
        if time.perf_counter() - started < motion.DT * 0.55:
            event["sim_jpeg"] = motion.render_jpeg(renderer, data)
        live.publish(event)
        delay = motion.DT - (time.perf_counter() - started)
        if delay > 0:
            time.sleep(delay)


def _play(
    robot,
    frames: list[dict[str, float]],
    model,
    data,
    renderer,
    plan: dict,
    cam=None,
    H: np.ndarray | None = None,
    trial: Path | None = None,
    stop: threading.Event | None = None,
) -> dict:
    """Send the recorded targets at the same rate as the sim with contact-aware grasp."""
    segments = plan.get("segments") or []
    names = [f"{name}.pos" for name in motion.JOINTS]
    held_grip: float | None = None
    contact_detected = False
    missed_air = False
    prev_present_g: float | None = None
    stall_count = 0
    actual_rows: list[list[float]] = []
    hover_end = next((int(seg["end"]) for seg in segments if seg["name"] == "hover → cerca"), -1)

    for i, raw_action in enumerate(frames):
        if stop is not None and stop.is_set():
            break
        started = time.perf_counter()
        seg_name = ""
        for seg in segments:
            if seg["start"] <= i <= seg["end"]:
                seg_name = seg["name"]
                local = (i - seg["start"]) / max(1, seg["end"] - seg["start"])
                s = 0.5 - 0.5 * float(np.cos(np.pi * local))
                break
        else:
            s = i / max(1, len(frames) - 1)

        action = raw_action
        if held_grip is not None and seg_name in HOLD_SEGMENTS:
            action = {**raw_action, "gripper.pos": held_grip}

        robot.send_action(action)

        # Read actual joint positions for contact detection and training logs.
        obs: dict | None = None
        try:
            obs = robot.get_observation()
            actual_rows.append([float(obs[n]) for n in names])
        except Exception:
            actual_rows.append([float(action[n]) for n in names])

        if seg_name == "abrir → cerrar" and held_grip is None and obs is not None:
            goal_g = float(action["gripper.pos"])
            present_g = float(obs["gripper.pos"])
            in_pinch_zone = present_g < GRIP_PINCH_ZONE
            lagging = (present_g - goal_g) >= GRIP_CONTACT_LAG
            stalled = prev_present_g is not None and abs(present_g - prev_present_g) < GRIP_STALL_STEP
            if in_pinch_zone and lagging and stalled:
                stall_count += 1
            else:
                stall_count = 0
            prev_present_g = present_g

            if stall_count >= 3:
                held_grip = max(4.0, present_g - GRIP_RELIEF)
                contact_detected = True
                print(
                    f"[contacto] pinza detenida en {held_grip:.1f} "
                    f"(present={present_g:.1f}, goal={goal_g:.1f})"
                )
            elif present_g <= GRIP_AIR_LIMIT and abs(present_g - goal_g) < GRIP_CONTACT_LAG:
                missed_air = True

        motion.apply_action(model, data, action)
        motion.follow_grasp(model, data)
        event = {
            "stage": "servos",
            "segment": seg_name,
            "frame_i": i,
            "n_frames": len(frames),
            "s": s,
            "joints": action,
            "tip_xy": motion.tip_xy(model, data),
            "marker_xy": motion.marker_xy(model, data),
            "plan": plan,
            "message": f"{seg_name or 'frame'} {i + 1}/{len(frames)}",
        }
        if time.perf_counter() - started < motion.DT * 0.55:
            event["sim_jpeg"] = motion.render_jpeg(renderer, data)

        # Stage 2 pre-pick hover snapshot (2 cm above marker) + periodic live camera feed.
        if cam is not None and (i == hover_end or i % 6 == 0):
            try:
                if i == hover_end:
                    time.sleep(0.35)
                live_bgr = cam.read()
                if H is not None:
                    pf = [float(data.geom("pad_fixed").xpos[0]), float(data.geom("pad_fixed").xpos[1])]
                    pj = [float(data.geom("pad_jaw").xpos[0]), float(data.geom("pad_jaw").xpos[1])]
                    live_bgr = table.draw_grasp_reticle(
                        live_bgr, H, plan.get("pick_xy", pf), 0.0, pad_fixed_xy=pf, pad_jaw_xy=pj
                    )
                if i == hover_end and trial is not None:
                    cv2.imwrite(str(trial / "hover.jpg"), live_bgr)
                    print(f"[stage2] hover verificado -> {trial.name}/hover.jpg")
                event["photo_jpeg"] = see.jpeg_b64(live_bgr)
            except Exception:
                pass

        live.publish(event)
        delay = motion.DT - (time.perf_counter() - started)
        if delay > 0:
            time.sleep(delay)

    if missed_air and not contact_detected:
        print("[aviso] la pinza cerró en el aire sin detectar contacto.")
    return {
        "contact": contact_detected,
        "missed_air": missed_air,
        "held_grip": held_grip,
        "actual_joints": actual_rows,
    }


def _save_trial(
    layout: dict,
    choice: dict,
    frames: list[dict[str, float]],
    physics: dict | None = None,
) -> Path:
    """Keep the photo, the map, and the joint path for this run."""
    folder = paths.TRIALS / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(folder / "frame.jpg"), layout["drawn"])
    names = [f"{name}.pos" for name in motion.JOINTS]
    joints = np.array([[frame[name] for name in names] for frame in frames], dtype=np.float32)
    np.savez_compressed(folder / "joints.npz", names=np.array(names), joints=joints)
    meta = {
        "marker_xy": layout["marker_xy"],
        "paper_xy": layout["paper_xy"],
        "yaw_deg": layout["yaw_deg"],
        "task": choice.get("task"),
        "n_frames": len(frames),
        "seconds": round(len(frames) * motion.DT, 1),
        "physics": physics or {},
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return folder


def _save_outcome(folder: Path, after_bgr: np.ndarray, play_info: dict, physics: dict) -> None:
    """Save post-episode photo, measured servo trajectory, and contact outcome."""
    cv2.imwrite(str(folder / "after.jpg"), after_bgr)
    names = [f"{name}.pos" for name in motion.JOINTS]
    actual = np.asarray(play_info.get("actual_joints") or [], dtype=np.float32)
    if actual.size:
        np.savez_compressed(folder / "actual_joints.npz", names=np.array(names), joints=actual)
    meta_path = folder / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    outcome = {
        "contact": bool(play_info.get("contact")),
        "missed_air": bool(play_info.get("missed_air")),
        "held_grip": play_info.get("held_grip"),
        "physics_lifted": bool(physics.get("lifted")),
    }
    if outcome["missed_air"] or not outcome["contact"]:
        before_img = cv2.imread(str(folder / "frame.jpg"))
        if before_img is not None:
            try:
                diag = see.diagnose_attempt(see.jpeg_b64(before_img), see.jpeg_b64(after_bgr), outcome)
                outcome["diagnosis"] = diag
                print(f"[diagnostico] {diag.get('cause', '')} -> {diag.get('fix', '')}")
            except Exception as exc:
                print(f"[aviso] diagnostico omitido: {exc}")
    meta["outcome"] = outcome
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
