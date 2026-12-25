package physics

import "testing"

func TestStoppingDistanceAndBlindTravel(t *testing.T) {
	sim := NewSimulator("REGIONAL_EMU", 144.0) // 40.0 m/s
	st := sim.Step(0.05, false, 1500.0)
	if st.BlindTravelMeters != 60.0 {
		t.Fatalf("expected 60.0m blind travel at 144 km/h, got %v", st.BlindTravelMeters)
	}
	if st.StoppingDistanceM < 690 || st.StoppingDistanceM > 702 {
		t.Fatalf("unexpected stopping distance: %v", st.StoppingDistanceM)
	}
}

func TestEmergencyBrakeDeceleratesFreightTrainToZero(t *testing.T) {
	sim := NewSimulator("HEAVY_FREIGHT", 72.0) // 20 m/s
	for i := 0; i < 900; i++ {
		sim.Step(0.05, true, 0)
	}
	if sim.SpeedKmh() != 0 {
		t.Fatalf("expected freight train to stop within 45s emergency brake, got %.2f km/h", sim.SpeedKmh())
	}
}

func TestAutoStationToStationJourneyLifecycle(t *testing.T) {
	sim := NewSimulator("REGIONAL_EMU", 0.0)
	sim.SetAutoJourney(true)

	// Starts in station dwell at 0 km/h (Standstill Suppression friendly)
	st := sim.Step(0.05, false, 0)
	if !st.AutoJourneyActive || st.JourneyPhase != "STATION_DWELL" || st.SpeedKmh != 0 {
		t.Fatalf("expected initial STATION_DWELL at 0 km/h, got %+v", st)
	}

	seenCruise := false
	seenRestrict := false
	arrivedNext := false
	for i := 0; i < 2400; i++ { // up to 120 seconds simulated
		st = sim.Step(0.05, false, 0)
		if st.JourneyPhase == "MAINLINE_CRUISE" && st.SpeedKmh >= 135.0 {
			seenCruise = true
		}
		if st.JourneyPhase == "SPEED_RESTRICTION" {
			seenRestrict = true
		}
		if st.CurrentStation == "River Bridge" && st.JourneyPhase == "STATION_DWELL" && st.SpeedKmh == 0 {
			arrivedNext = true
			break
		}
	}
	if !seenCruise || !seenRestrict || !arrivedNext {
		t.Fatalf("expected full journey phases (cruise=%v, restrict=%v, arrived=%v), last=%+v", seenCruise, seenRestrict, arrivedNext, st)
	}

	// Manual speed slider override must disengage Auto Journey
	sim.SetTargetSpeed(60.0)
	stManual := sim.Step(0.05, false, 0)
	if stManual.AutoJourneyActive || stManual.JourneyPhase != "MANUAL_CONTROL" {
		t.Fatalf("expected manual speed override to disable auto journey, got %+v", stManual)
	}
}
