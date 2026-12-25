package protocol

// PerceptionInput mirrors Python's BiometricFrame JSON + optional JPEG preview.
type PerceptionInput struct {
	TimestampMs          int64            `json:"timestamp_ms"`
	Seq                  int64            `json:"seq"`
	DriverID             string           `json:"driver_id"`
	PerceptionEngine     string           `json:"perception_engine"`
	FaceDetected         bool             `json:"face_detected"`
	Calibrated           bool             `json:"calibrated"`
	CalibrationStage     string           `json:"calibration_stage"`
	CalibrationProgress  float64          `json:"calibration_progress"`
	CalibrationMessage   string           `json:"calibration_message"`
	RawEAR               float64          `json:"raw_ear"`
	PoseCompensatedEAR   float64          `json:"pose_compensated_ear"`
	NearNormalized       float64          `json:"near_normalized"`
	ApertureFused        float64          `json:"aperture_fused"`
	RawMAR               float64          `json:"raw_mar"`
	JawOpenBS            float64          `json:"jaw_open_bs"`
	EyeBlinkBS           float64          `json:"eye_blink_bs"`
	PerclosP80           float64          `json:"perclos_p80"`
	BlinkRateBPM         float64          `json:"blink_rate_bpm"`
	HeavyBlinkCount60s   int              `json:"heavy_blink_count_60s"`
	LastBlinkDurationMs  float64          `json:"last_blink_duration_ms"`
	EyeState             string           `json:"eye_state"`
	ActiveClosureMs      float64          `json:"active_closure_ms"`
	MicrosleepActive     bool             `json:"microsleep_active"`
	MicrosleepCountSess  int              `json:"microsleep_count_session"`
	YawnActive           bool             `json:"yawn_active"`
	YawnsPerMin          float64          `json:"yawns_per_min"`
	HeadNodDetected      bool             `json:"head_nod_detected"`
	GazeZone             string           `json:"gaze_zone"`
	DistractionDurationS float64          `json:"distraction_duration_s"`
	HeadPose             HeadPose         `json:"head_pose"`
	Quality              QualityMetrics   `json:"quality"`
	FatigueIndex         float64          `json:"fatigue_index"`
	FatigueLevel         string           `json:"fatigue_level"`
	XAI                  XaiBreakdown     `json:"xai"`
	Latency              PipelineLatency  `json:"latency"`
	Overlay              *LandmarkOverlay `json:"overlay,omitempty"`
	FrameJpegB64         string           `json:"frame_jpeg_b64,omitempty"`
}

type HeadPose struct {
	PitchDeg    float64 `json:"pitch_deg"`
	YawDeg      float64 `json:"yaw_deg"`
	RollDeg     float64 `json:"roll_deg"`
	RelPitchDeg float64 `json:"rel_pitch_deg"`
	RelYawDeg   float64 `json:"rel_yaw_deg"`
	RelRollDeg  float64 `json:"rel_roll_deg"`
}

type QualityMetrics struct {
	LuminanceMean    float64 `json:"luminance_mean"`
	ContrastStd      float64 `json:"contrast_std"`
	BlurLaplacianVar float64 `json:"blur_laplacian_var"`
	ClaheActive      bool    `json:"clahe_active"`
	Health           string  `json:"health"`
	Confidence       float64 `json:"confidence"`
}

type XaiBreakdown struct {
	PerclosPts         float64 `json:"perclos_pts"`
	HeavyBlinkPts      float64 `json:"heavy_blink_pts"`
	MicrosleepPts      float64 `json:"microsleep_pts"`
	HeadNodPts         float64 `json:"head_nod_pts"`
	YawnPts            float64 `json:"yawn_pts"`
	GazeDistractionPts float64 `json:"gaze_distraction_pts"`
	TotalScore         float64 `json:"total_score"`
	DominantFactor     string  `json:"dominant_factor"`
}

type PipelineLatency struct {
	CaptureMs    float64 `json:"capture_ms"`
	PreprocessMs float64 `json:"preprocess_ms"`
	InferenceMs  float64 `json:"inference_ms"`
	AnalyticsMs  float64 `json:"analytics_ms"`
	TotalMs      float64 `json:"total_ms"`
	FPS          float64 `json:"fps"`
}

type LandmarkOverlay struct {
	LeftEyePts  [][]float64 `json:"left_eye_pts"`
	RightEyePts [][]float64 `json:"right_eye_pts"`
	MouthPts    [][]float64 `json:"mouth_pts"`
	IrisCenters [][]float64 `json:"iris_centers"`
	FaceOvalPts [][]float64 `json:"face_oval_pts"`
}

type SifaStatus struct {
	State              string  `json:"state"`
	Mode               string  `json:"mode"`
	PedalPressed       bool    `json:"pedal_pressed"`
	AdaptiveLimitSec   float64 `json:"adaptive_limit_sec"`
	TimeRemainingSec   float64 `json:"time_remaining_sec"`
	PhaseDurationSec   float64 `json:"phase_duration_sec"`
	PhaseProgressRatio float64 `json:"phase_progress_ratio"`
	SensorOnline       bool    `json:"sensor_online"`
	FailSafeDegraded   bool    `json:"fail_safe_degraded"`
	TriggerReason      string  `json:"trigger_reason"`
	OpticalLamp        bool    `json:"optical_lamp"`
	AcousticHorn       bool    `json:"acoustic_horn"`
	EmergencyBrake     bool    `json:"emergency_brake"`
}

type BrakingPhysicsState struct {
	TrainProfile         string  `json:"train_profile"`
	SpeedKmh             float64 `json:"speed_kmh"`
	TargetSpeedKmh       float64 `json:"target_speed_kmh"`
	EmergencyDecelMPS2   float64 `json:"emergency_decel_mps2"`
	BrakeBuildUpSec      float64 `json:"brake_buildup_sec"`
	BlindTravelMeters    float64 `json:"blind_travel_meters"`
	Projected15sBlindM   float64 `json:"projected_15s_blind_m"`
	StoppingDistanceM    float64 `json:"stopping_distance_m"`
	EstimatedStopTimeSec float64 `json:"estimated_stop_time_sec"`
	AutoJourneyActive    bool    `json:"auto_journey_active"`
	JourneyPhase         string  `json:"journey_phase"`
	CurrentStation       string  `json:"current_station"`
	NextStation          string  `json:"next_station"`
	DistanceToNextKm     float64 `json:"distance_to_next_km"`
	SpeedLimitKmh        float64 `json:"speed_limit_kmh"`
}

type CabStateBroadcast struct {
	ServerTimestampMs int64               `json:"server_timestamp_ms"`
	Sifa              SifaStatus          `json:"sifa"`
	Physics           BrakingPhysicsState `json:"physics"`
	Perception        *PerceptionInput    `json:"perception,omitempty"`
	JruEventCount     int64               `json:"jru_event_count"`
}

type CabCommand struct {
	Type    string                 `json:"type"`
	Payload map[string]interface{} `json:"payload,omitempty"`
}

type TraceSample struct {
	TimestampMs  int64   `json:"timestamp_ms"`
	Near         float64 `json:"near"`
	PerclosP80   float64 `json:"perclos_p80"`
	FatigueIndex float64 `json:"fatigue_index"`
	SpeedKmh     float64 `json:"speed_kmh"`
	SifaState    string  `json:"sifa_state"`
}

type JruEventRecord struct {
	ID              int64         `json:"id"`
	TimestampMs     int64         `json:"timestamp_ms"`
	EventType       string        `json:"event_type"`
	SifaState       string        `json:"sifa_state"`
	TrainProfile    string        `json:"train_profile"`
	SpeedKmh        float64       `json:"speed_kmh"`
	FatigueIndex    float64       `json:"fatigue_index"`
	PerclosP80      float64       `json:"perclos_p80"`
	BlindTravelM    float64       `json:"blind_travel_m"`
	StoppingDistM   float64       `json:"stopping_dist_m"`
	DominantFactor  string        `json:"dominant_factor"`
	PreEventTrace   []TraceSample `json:"pre_event_trace,omitempty"`
	SnapshotJpegB64 string        `json:"snapshot_jpeg_b64,omitempty"`
	PrevHash        string        `json:"prev_hash"`
	RecordHash      string        `json:"record_hash"`
}

type DriverProfileRecord struct {
	DriverID        string  `json:"driver_id"`
	EarOpen         float64 `json:"ear_open"`
	EarClosed       float64 `json:"ear_closed"`
	NeutralPitchDeg float64 `json:"neutral_pitch_deg"`
	NeutralYawDeg   float64 `json:"neutral_yaw_deg"`
	NeutralRollDeg  float64 `json:"neutral_roll_deg"`
	UpdatedAtMs     int64   `json:"updated_at_ms"`
}
