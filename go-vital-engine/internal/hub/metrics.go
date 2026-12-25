package hub

import (
	"fmt"
	"strings"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/sifa"
)

var allSifaStates = []string{
	sifa.StateStandstillSuppressed,
	sifa.StateVigilant,
	sifa.StateOpticalPreWarning,
	sifa.StateAcousticAlarm,
	sifa.StatePenaltyBrake,
}

func boolToFloat(v bool) float64 {
	if v {
		return 1
	}
	return 0
}

func sifaStateLevel(state string) int {
	switch state {
	case sifa.StateStandstillSuppressed:
		return 0
	case sifa.StateVigilant:
		return 1
	case sifa.StateOpticalPreWarning:
		return 2
	case sifa.StateAcousticAlarm:
		return 3
	case sifa.StatePenaltyBrake:
		return 4
	default:
		return 0
	}
}

// RenderPrometheusMetrics exposes vital Sifa, physics, JRU, and perception telemetry
// in standard Prometheus text exposition format (version 0.0.4).
func (h *Hub) RenderPrometheusMetrics() string {
	h.mu.RLock()
	st := h.latestSifa
	phys := h.latestPhysics
	perc := h.latestPerc
	cabClients := len(h.cabClients)
	pyWorkers := len(h.pyWorkers)
	h.mu.RUnlock()

	jruCount := h.jruRec.Count()
	activeState := st.State
	if activeState == "" {
		activeState = sifa.StateStandstillSuppressed
	}

	var b strings.Builder

	b.WriteString("# HELP railvigil_sifa_state Current UIC 641 Digital Sifa state (one-hot).\n")
	b.WriteString("# TYPE railvigil_sifa_state gauge\n")
	for _, s := range allSifaStates {
		v := 0
		if activeState == s {
			v = 1
		}
		fmt.Fprintf(&b, "railvigil_sifa_state{state=\"%s\"} %d\n", s, v)
	}

	b.WriteString("# HELP railvigil_sifa_state_level Numeric severity of Sifa state (0=Standstill, 1=Vigilant, 2=Optical, 3=Acoustic, 4=EmergencyBrake).\n")
	b.WriteString("# TYPE railvigil_sifa_state_level gauge\n")
	fmt.Fprintf(&b, "railvigil_sifa_state_level %d\n", sifaStateLevel(activeState))

	b.WriteString("# HELP railvigil_sifa_adaptive_limit_seconds Current adaptive UIC 641 vigilance hold limit.\n")
	b.WriteString("# TYPE railvigil_sifa_adaptive_limit_seconds gauge\n")
	fmt.Fprintf(&b, "railvigil_sifa_adaptive_limit_seconds %.2f\n", st.AdaptiveLimitSec)

	b.WriteString("# HELP railvigil_sifa_time_remaining_seconds Seconds remaining in active Sifa phase.\n")
	b.WriteString("# TYPE railvigil_sifa_time_remaining_seconds gauge\n")
	fmt.Fprintf(&b, "railvigil_sifa_time_remaining_seconds %.2f\n", st.TimeRemainingSec)

	b.WriteString("# HELP railvigil_failsafe_active 1 when Go vital watchdog is operating in classic 30s fail-safe fallback.\n")
	b.WriteString("# TYPE railvigil_failsafe_active gauge\n")
	fmt.Fprintf(&b, "railvigil_failsafe_active %.0f\n", boolToFloat(st.FailSafeDegraded))

	b.WriteString("# HELP railvigil_sensor_online 1 when non-vital perception telemetry is healthy and fresh.\n")
	b.WriteString("# TYPE railvigil_sensor_online gauge\n")
	fmt.Fprintf(&b, "railvigil_sensor_online %.0f\n", boolToFloat(st.SensorOnline))

	b.WriteString("# HELP railvigil_train_speed_kmh Current simulated train speed in km/h.\n")
	b.WriteString("# TYPE railvigil_train_speed_kmh gauge\n")
	fmt.Fprintf(&b, "railvigil_train_speed_kmh %.2f\n", phys.SpeedKmh)

	b.WriteString("# HELP railvigil_stopping_distance_meters Emergency stopping distance at current speed.\n")
	b.WriteString("# TYPE railvigil_stopping_distance_meters gauge\n")
	fmt.Fprintf(&b, "railvigil_stopping_distance_meters %.2f\n", phys.StoppingDistanceM)

	b.WriteString("# HELP railvigil_blind_travel_meters Live distance traveled blind during active microsleep.\n")
	b.WriteString("# TYPE railvigil_blind_travel_meters gauge\n")
	fmt.Fprintf(&b, "railvigil_blind_travel_meters %.2f\n", phys.BlindTravelMeters)

	b.WriteString("# HELP railvigil_auto_journey_active 1 when Auto Station-to-Station Journey mode is active.\n")
	b.WriteString("# TYPE railvigil_auto_journey_active gauge\n")
	fmt.Fprintf(&b, "railvigil_auto_journey_active %.0f\n", boolToFloat(phys.AutoJourneyActive))

	var fatigue, perclos, aperture, fps, capMs, prepMs, infMs, anaMs, totMs float64
	if perc != nil {
		fatigue = perc.FatigueIndex
		perclos = perc.PerclosP80
		aperture = perc.ApertureFused
		fps = perc.Latency.FPS
		capMs = perc.Latency.CaptureMs
		prepMs = perc.Latency.PreprocessMs
		infMs = perc.Latency.InferenceMs
		anaMs = perc.Latency.AnalyticsMs
		totMs = perc.Latency.TotalMs
	}

	b.WriteString("# HELP railvigil_fatigue_index Explainable driver fatigue index (0-100).\n")
	b.WriteString("# TYPE railvigil_fatigue_index gauge\n")
	fmt.Fprintf(&b, "railvigil_fatigue_index %.2f\n", fatigue)

	b.WriteString("# HELP railvigil_perclos_p80 Rolling 60s NHTSA PERCLOS P80 percentage (0-100).\n")
	b.WriteString("# TYPE railvigil_perclos_p80 gauge\n")
	fmt.Fprintf(&b, "railvigil_perclos_p80 %.2f\n", perclos)

	b.WriteString("# HELP railvigil_aperture_fused Normalized pose-compensated + blendshape eye aperture (0-1).\n")
	b.WriteString("# TYPE railvigil_aperture_fused gauge\n")
	fmt.Fprintf(&b, "railvigil_aperture_fused %.3f\n", aperture)

	b.WriteString("# HELP railvigil_perception_fps End-to-end perception pipeline throughput in frames per second.\n")
	b.WriteString("# TYPE railvigil_perception_fps gauge\n")
	fmt.Fprintf(&b, "railvigil_perception_fps %.2f\n", fps)

	b.WriteString("# HELP railvigil_perception_capture_ms Frame capture latency in milliseconds.\n")
	b.WriteString("# TYPE railvigil_perception_capture_ms gauge\n")
	fmt.Fprintf(&b, "railvigil_perception_capture_ms %.2f\n", capMs)

	b.WriteString("# HELP railvigil_perception_preprocess_ms Quality gate and CLAHE preprocessing latency in milliseconds.\n")
	b.WriteString("# TYPE railvigil_perception_preprocess_ms gauge\n")
	fmt.Fprintf(&b, "railvigil_perception_preprocess_ms %.2f\n", prepMs)

	b.WriteString("# HELP railvigil_perception_inference_ms CPU neural perception inference latency in milliseconds.\n")
	b.WriteString("# TYPE railvigil_perception_inference_ms gauge\n")
	fmt.Fprintf(&b, "railvigil_perception_inference_ms %.2f\n", infMs)

	b.WriteString("# HELP railvigil_perception_analytics_ms Biometrics and XAI scoring latency in milliseconds.\n")
	b.WriteString("# TYPE railvigil_perception_analytics_ms gauge\n")
	fmt.Fprintf(&b, "railvigil_perception_analytics_ms %.2f\n", anaMs)

	b.WriteString("# HELP railvigil_perception_total_ms Total per-frame perception pipeline latency in milliseconds.\n")
	b.WriteString("# TYPE railvigil_perception_total_ms gauge\n")
	fmt.Fprintf(&b, "railvigil_perception_total_ms %.2f\n", totMs)

	b.WriteString("# HELP railvigil_jru_events_total Total tamper-evident JRU forensic events recorded.\n")
	b.WriteString("# TYPE railvigil_jru_events_total counter\n")
	fmt.Fprintf(&b, "railvigil_jru_events_total %d\n", jruCount)

	b.WriteString("# HELP railvigil_connected_cab_clients Number of active WebSocket Cab DMI browser clients.\n")
	b.WriteString("# TYPE railvigil_connected_cab_clients gauge\n")
	fmt.Fprintf(&b, "railvigil_connected_cab_clients %d\n", cabClients)

	b.WriteString("# HELP railvigil_connected_perception_workers Number of active Python perception workers.\n")
	b.WriteString("# TYPE railvigil_connected_perception_workers gauge\n")
	fmt.Fprintf(&b, "railvigil_connected_perception_workers %d\n", pyWorkers)

	return b.String()
}
