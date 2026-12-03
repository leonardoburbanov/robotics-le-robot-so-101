/** Robot job currently owned by so101.serve. */
export type JobState = {
  name: string | null;
  status: "idle" | "running";
  error: string | null;
};

/** One prompt the calibration job is waiting on. keys are the actions the panel may send. */
export type CalibPrompt = {
  prompt: string;
  keys: string[];
  photo_jpeg: string | null;
};

/** Result of one marker check: geometry first, then the model's sentence if it is outside. */
export type VisionResult = {
  inside: boolean;
  model: string;
  photo_jpeg: string;
  choice: { marker_inside?: boolean; task?: string } | null;
  map: string | null;
};

/** Disk-backed setup progress reported by GET /status. */
export type SetupStatus = {
  openrouter: boolean;
  profile: boolean;
  calib: boolean;
  tips: boolean;
  grasp: boolean;
  model: string;
  leader_port: string;
  follower_port: string;
};

/** Top-level console screen. */
export type View = "journey" | "calibrate" | "vision" | "monitor" | "settings";

/** Live state pushed by so101.live, so101.watch and so101.serve. */
export type LiveState = {
  stage?: string;
  message?: string;
  stages?: string[];
  photo_jpeg?: string;
  sim_jpeg?: string;
  marker_xy?: number[];
  paper_xy?: number[];
  paper_half?: number[];
  yaw_deg?: number;
  pixel_xy?: number[];
  H?: number[][];
  marker_corners?: number[][];
  tip_xy?: number[];
  inside?: boolean;
  map?: string;
  choice?: { marker_inside?: boolean; task?: string };
  plan?: {
    pick_xy?: number[];
    drop_xy?: number[];
    drop_offset?: number[];
    segments?: { name: string; start: number; end: number; seconds: number }[];
    lam?: number;
  };
  n_frames?: number;
  frame_i?: number;
  seconds?: number;
  s?: number;
  joints?: Record<string, number>;
  segment?: string;
  demo?: boolean;
  trial?: string;
  job?: JobState;
  calib?: CalibPrompt | null;
  vision?: VisionResult;
};
