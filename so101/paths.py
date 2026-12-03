"""Repo paths used by the watch cycle and setup tools."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENE = ROOT / "Simulation" / "SO101" / "scene.xml"
DATA = ROOT / "data"
CALIB = DATA / "table_calib.npz"
TIPS = DATA / "table_tips.npz"
GRASP_POSE = DATA / "grasp_pose.json"
PROFILE = DATA / "robot_profile.json"
TRIALS = DATA / "trials"
ENV = ROOT / ".env"
CALIB_SHOT = ROOT / "p23_calib.jpg"
