export interface HeadPose {
  pitch_deg: number;
  yaw_deg: number;
  roll_deg: number;
  rel_pitch_deg: number;
  rel_yaw_deg: number;
  rel_roll_deg: number;
}

export interface QualityMetrics {
  luminance_mean: number;
  contrast_std: number;
  blur_laplacian_var: number;
  clahe_active: boolean;
  health: string;
  confidence: number;
}

export interface XaiBreakdown {
  perclos_pts: number;
  heavy_blink_pts: number;
  microsleep_pts: number;
  head_nod_pts: number;
  yawn_pts: number;
  gaze_distraction_pts: number;
  total_score: number;
  dominant_factor: string;
}

export interface PipelineLatency {
  capture_ms: number;
  preprocess_ms: number;
  inference_ms: number;
  analytics_ms: number;
  total_ms: number;
  fps: number;
}

export interface PerceptionInput {
  timestamp_ms: number;
  seq: number;
  driver_id: string;
  perception_engine: string;
  face_detected: boolean;
  calibrated: boolean;
  calibration_stage: string;
  calibration_progress: number;
  calibration_message: string;
  raw_ear: number;
  pose_compensated_ear: number;
  near_normalized: number;
  aperture_fused: number;
  raw_mar: number;
  jaw_open_bs: number;
  eye_blink_bs: number;
  perclos_p80: number;
  blink_rate_bpm: number;
  heavy_blink_count_60s: number;
  last_blink_duration_ms: number;
  eye_state: string;
  active_closure_ms: number;
  microsleep_active: boolean;
  microsleep_count_session: number;
  yawn_active: boolean;
  yawns_per_min: number;
  head_nod_detected: boolean;
  gaze_zone: string;
  distraction_duration_s: number;
  head_pose: HeadPose;
  quality: QualityMetrics;
  fatigue_index: number;
  fatigue_level: string;
  xai: XaiBreakdown;
  latency: PipelineLatency;
  frame_jpeg_b64?: string;
}

export interface SifaStatus {
  state: string;
  mode: string;
  pedal_pressed: boolean;
  adaptive_limit_sec: number;
  time_remaining_sec: number;
  phase_duration_sec: number;
  phase_progress_ratio: number;
  sensor_online: boolean;
  fail_safe_degraded: boolean;
  trigger_reason: string;
  optical_lamp: boolean;
  acoustic_horn: boolean;
  emergency_brake: boolean;
}

export interface BrakingPhysicsState {
  train_profile: string;
  speed_kmh: number;
  target_speed_kmh: number;
  emergency_decel_mps2: number;
  brake_buildup_sec: number;
  blind_travel_meters: number;
  projected_15s_blind_m: number;
  stopping_distance_m: number;
  estimated_stop_time_sec: number;
  auto_journey_active: boolean;
  journey_phase: string;
  current_station: string;
  next_station: string;
  distance_to_next_km: number;
  speed_limit_kmh: number;
}

export interface CabStateBroadcast {
  server_timestamp_ms: number;
  sifa: SifaStatus;
  physics: BrakingPhysicsState;
  perception?: PerceptionInput;
  jru_event_count: number;
}

export interface TraceSample {
  timestamp_ms: number;
  near: number;
  perclos_p80: number;
  fatigue_index: number;
  speed_kmh: number;
  sifa_state: string;
}

export interface JruEventRecord {
  id: number;
  timestamp_ms: number;
  event_type: string;
  sifa_state: string;
  train_profile: string;
  speed_kmh: number;
  fatigue_index: number;
  perclos_p80: number;
  blind_travel_m: number;
  stopping_dist_m: number;
  dominant_factor: string;
  pre_event_trace?: TraceSample[];
  snapshot_jpeg_b64?: string;
  prev_hash: string;
  record_hash: string;
}

export interface ChainVerifyResult {
  valid: boolean;
  total_records: number;
  first_broken_id: number;
}

export interface DriverProfileRecord {
  driver_id: string;
  ear_open: number;
  ear_closed: number;
  neutral_pitch_deg: number;
  neutral_yaw_deg: number;
  neutral_roll_deg: number;
  updated_at_ms: number;
}
