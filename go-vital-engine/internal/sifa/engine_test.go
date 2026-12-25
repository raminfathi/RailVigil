package sifa

import (
	"testing"
	"time"
)

func healthyTel(now time.Time, fatigue float64, microsleep bool) TelemetrySummary {
	return TelemetrySummary{
		Seen:             true,
		LastReceivedAt:   now,
		Health:           "OK",
		FatigueIndex:     fatigue,
		MicrosleepActive: microsleep,
		ActiveClosureMs:  1300,
	}
}

func TestStandstillSuppressionAndHoldReleaseCycle(t *testing.T) {
	eng := NewEngine(DefaultConfig())
	t0 := time.Now()

	res := eng.Step(t0, 0.0, healthyTel(t0, 80, false))
	if res.Status.State != StateStandstillSuppressed {
		t.Fatalf("expected standstill suppression, got %s", res.Status.State)
	}

	t1 := t0.Add(1 * time.Second)
	res = eng.Step(t1, 80.0, healthyTel(t1, 10, false))
	if res.Status.State != StateVigilant || res.Status.AdaptiveLimitSec != 30.0 {
		t.Fatalf("unexpected state/limit: %+v", res.Status)
	}

	t2 := t1.Add(30100 * time.Millisecond)
	res = eng.Step(t2, 80.0, healthyTel(t2, 10, false))
	if res.Status.State != StateOpticalPreWarning || !res.Status.OpticalLamp || res.Status.PhaseDurationSec != 2.5 {
		t.Fatalf("expected optical pre-warning after 30s hold, got %+v", res.Status)
	}

	eng.SetPedalPressed(false, t2.Add(100*time.Millisecond))
	eng.SetPedalPressed(true, t2.Add(250*time.Millisecond))
	res = eng.Step(t2.Add(300*time.Millisecond), 80.0, healthyTel(t2.Add(300*time.Millisecond), 10, false))
	if res.Status.State != StateVigilant {
		t.Fatalf("expected reset to VIGILANT after pedal cycle, got %s", res.Status.State)
	}
}

func TestSlumpUnpressedEscalatesToPenaltyBrakeAndLatches(t *testing.T) {
	eng := NewEngine(DefaultConfig())
	t0 := time.Now()
	eng.Step(t0, 90.0, healthyTel(t0, 0, false))

	eng.SetPedalPressed(false, t0.Add(100*time.Millisecond))
	res := eng.Step(t0.Add(2700*time.Millisecond), 90.0, healthyTel(t0.Add(2700*time.Millisecond), 0, false))
	if res.Status.State != StateOpticalPreWarning {
		t.Fatalf("expected optical warning after slump grace, got %s", res.Status.State)
	}

	res = eng.Step(t0.Add(5300*time.Millisecond), 90.0, healthyTel(t0.Add(5300*time.Millisecond), 0, false))
	if res.Status.State != StateAcousticAlarm || !res.Status.AcousticHorn {
		t.Fatalf("expected acoustic alarm, got %s", res.Status.State)
	}

	res = eng.Step(t0.Add(7900*time.Millisecond), 90.0, healthyTel(t0.Add(7900*time.Millisecond), 0, false))
	if res.Status.State != StatePenaltyBrake || !res.Status.EmergencyBrake {
		t.Fatalf("expected penalty emergency brake, got %s", res.Status.State)
	}

	if eng.ResetEmergencyBrake(20.0, t0.Add(8*time.Second)) {
		t.Fatal("should not allow emergency brake reset while train is moving")
	}
	if !eng.ResetEmergencyBrake(0.0, t0.Add(12*time.Second)) {
		t.Fatal("expected emergency brake reset to succeed at standstill")
	}
}

func TestFailSafeWatchdogOnDeadPythonWorker(t *testing.T) {
	eng := NewEngine(DefaultConfig())
	t0 := time.Now()
	stale := TelemetrySummary{
		Seen:           true,
		LastReceivedAt: t0.Add(-5 * time.Second),
		Health:         "OK",
		FatigueIndex:   90.0,
	}
	res := eng.Step(t0, 120.0, stale)
	if !res.Status.FailSafeDegraded || res.Status.SensorOnline {
		t.Fatalf("expected fail-safe degraded mode when telemetry is stale")
	}
	if res.Status.AdaptiveLimitSec != 30.0 {
		t.Fatalf("expected strict 30s baseline fallback in fail-safe mode, got %v", res.Status.AdaptiveLimitSec)
	}
}

func TestAdaptiveShorteningAndMicrosleepTrigger(t *testing.T) {
	eng := NewEngine(DefaultConfig())
	t0 := time.Now()
	res := eng.Step(t0, 165.0, healthyTel(t0, 80.0, false))
	if res.Status.AdaptiveLimitSec != 7.2 {
		t.Fatalf("expected adaptive limit 7.2s at high fatigue + 165 km/h, got %v", res.Status.AdaptiveLimitSec)
	}

	t1 := t0.Add(200 * time.Millisecond)
	res = eng.Step(t1, 165.0, healthyTel(t1, 80.0, true))
	if res.Status.State != StateOpticalPreWarning {
		t.Fatalf("expected immediate optical warning on microsleep, got %s", res.Status.State)
	}
}
