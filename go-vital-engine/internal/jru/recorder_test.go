package jru

import (
	"path/filepath"
	"testing"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
)

func TestHashChainedJruIntegrityAndTamperDetection(t *testing.T) {
	dbPath := filepath.Join(t.TempDir(), "jru_test.db")
	rec, err := NewRecorder(dbPath)
	if err != nil {
		t.Fatalf("failed to init recorder: %v", err)
	}
	defer rec.Close()

	rec.PushTraceSample(protocol.TraceSample{TimestampMs: 1000, Near: 0.85, SpeedKmh: 120})
	_, err = rec.RecordEvent(protocol.JruEventRecord{
		TimestampMs:    1100,
		EventType:      "ACOUSTIC_SIFA_ALARM",
		SifaState:      "ACOUSTIC_SIFA_ALARM",
		TrainProfile:   "REGIONAL_EMU",
		SpeedKmh:       120.5,
		FatigueIndex:   74.2,
		PerclosP80:     19.4,
		BlindTravelM:   40.2,
		StoppingDistM:  490.0,
		DominantFactor: "MICROSLEEP",
	})
	if err != nil {
		t.Fatalf("record 1 failed: %v", err)
	}

	_, err = rec.RecordEvent(protocol.JruEventRecord{
		TimestampMs:    3600,
		EventType:      "PENALTY_EMERGENCY_BRAKE",
		SifaState:      "PENALTY_EMERGENCY_BRAKE",
		TrainProfile:   "REGIONAL_EMU",
		SpeedKmh:       120.5,
		FatigueIndex:   88.0,
		PerclosP80:     24.0,
		BlindTravelM:   52.0,
		StoppingDistM:  490.0,
		DominantFactor: "MICROSLEEP",
	})
	if err != nil {
		t.Fatalf("record 2 failed: %v", err)
	}

	v1, err := rec.VerifyChain()
	if err != nil || !v1.Valid || v1.TotalRecords != 2 {
		t.Fatalf("expected valid 2-record hash chain, got %+v (err=%v)", v1, err)
	}

	// Simulate malicious tampering in SQLite -> VerifyChain MUST catch id=1
	if _, err := rec.db.Exec(`UPDATE jru_events SET fatigue_index = 5.0 WHERE id = 1`); err != nil {
		t.Fatalf("tamper SQL failed: %v", err)
	}
	v2, err := rec.VerifyChain()
	if err != nil || v2.Valid || v2.FirstBrokenID != 1 {
		t.Fatalf("expected tamper detection on id=1, got %+v (err=%v)", v2, err)
	}
}
