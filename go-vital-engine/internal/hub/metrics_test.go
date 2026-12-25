package hub

import (
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/dispatcher"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/jru"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/physics"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/sifa"
)

func TestPrometheusMetricsExposition(t *testing.T) {
	rec, err := jru.NewRecorder(filepath.Join(t.TempDir(), "metrics_test.db"))
	if err != nil {
		t.Fatalf("failed to create recorder: %v", err)
	}
	defer rec.Close()

	h := New(
		sifa.NewEngine(sifa.DefaultConfig()),
		physics.NewSimulator("REGIONAL_EMU", 110.0),
		rec,
		dispatcher.NewFromEnv(),
	)

	h.mu.Lock()
	h.latestPerc = &protocol.PerceptionInput{
		Seq:           10,
		FaceDetected:  true,
		FatigueIndex:  42.5,
		PerclosP80:    12.3,
		ApertureFused: 0.88,
		Quality:       protocol.QualityMetrics{Health: "OK", Confidence: 1.0},
		Latency: protocol.PipelineLatency{
			CaptureMs:    1.2,
			PreprocessMs: 0.9,
			InferenceMs:  21.4,
			AnalyticsMs:  0.4,
			TotalMs:      23.9,
			FPS:          33.5,
		},
	}
	h.telSeen = true
	h.lastPercTime = time.Now()
	h.mu.Unlock()

	h.tick(time.Now())
	out := h.RenderPrometheusMetrics()

	required := []string{
		`railvigil_sifa_state{state="VIGILANT"} 1`,
		`railvigil_fatigue_index 42.50`,
		`railvigil_perclos_p80 12.30`,
		`railvigil_failsafe_active 0`,
		`railvigil_perception_inference_ms 21.40`,
		`railvigil_jru_events_total 0`,
	}
	for _, needle := range required {
		if !strings.Contains(out, needle) {
			t.Fatalf("missing expected Prometheus metric %q in output:\n%s", needle, out)
		}
	}
}
