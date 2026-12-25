package physics

import (
	"math"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
)

type TrainSpec struct {
	Name               string
	MaxSpeedKmh        float64
	CruiseSpeedKmh     float64
	EmergencyDecelMPS2 float64
	BrakeBuildUpSec    float64
}

var Profiles = map[string]TrainSpec{
	"REGIONAL_EMU": {
		Name:               "REGIONAL_EMU",
		MaxSpeedKmh:        160.0,
		CruiseSpeedKmh:     140.0,
		EmergencyDecelMPS2: 1.25,
		BrakeBuildUpSec:    1.4,
	},
	"HIGHSPEED_ICE": {
		Name:               "HIGHSPEED_ICE",
		MaxSpeedKmh:        250.0,
		CruiseSpeedKmh:     210.0,
		EmergencyDecelMPS2: 1.15,
		BrakeBuildUpSec:    1.8,
	},
	"HEAVY_FREIGHT": {
		Name:               "HEAVY_FREIGHT",
		MaxSpeedKmh:        100.0,
		CruiseSpeedKmh:     90.0,
		EmergencyDecelMPS2: 0.65,
		BrakeBuildUpSec:    4.5,
	},
}

var corridorStations = []string{
	"Central Terminal",
	"River Bridge",
	"North Junction",
	"Airport Hub",
}

const (
	legLengthMeters    = 1800.0
	stationDwellSec    = 6.0
	restrictStartM     = 950.0
	approachStartM     = 1400.0
	restrictedSpeedKmh = 80.0
)

type Simulator struct {
	profile        TrainSpec
	speedKmh       float64
	targetSpeedKmh float64
	brakingElapsed float64
	inEmergency    bool

	// Auto Station-to-Station Journey Mode
	autoJourney  bool
	stationIdx   int
	legDistM     float64
	dwellRemSec  float64
	journeyPhase string
	speedLimit   float64
}

func NewSimulator(profileName string, initialTargetKmh float64) *Simulator {
	spec, ok := Profiles[profileName]
	if !ok {
		spec = Profiles["REGIONAL_EMU"]
	}
	clamped := math.Max(0, math.Min(spec.MaxSpeedKmh, initialTargetKmh))
	return &Simulator{
		profile:        spec,
		speedKmh:       clamped,
		targetSpeedKmh: clamped,
		journeyPhase:   "MANUAL_CONTROL",
		speedLimit:     spec.MaxSpeedKmh,
	}
}

func (s *Simulator) ProfileName() string {
	return s.profile.Name
}

func (s *Simulator) SetProfile(name string) {
	if spec, ok := Profiles[name]; ok {
		s.profile = spec
		if s.targetSpeedKmh > spec.MaxSpeedKmh {
			s.targetSpeedKmh = spec.MaxSpeedKmh
		}
		if s.speedKmh > spec.MaxSpeedKmh {
			s.speedKmh = spec.MaxSpeedKmh
		}
		if !s.autoJourney {
			s.speedLimit = spec.MaxSpeedKmh
		}
	}
}

func (s *Simulator) SetTargetSpeed(kmh float64) {
	// Manual speed override disengages Auto Cab Run so operator command always wins
	s.autoJourney = false
	s.journeyPhase = "MANUAL_CONTROL"
	s.speedLimit = s.profile.MaxSpeedKmh
	s.targetSpeedKmh = math.Max(0, math.Min(s.profile.MaxSpeedKmh, kmh))
}

func (s *Simulator) SetAutoJourney(enabled bool) {
	s.autoJourney = enabled
	if !enabled {
		s.journeyPhase = "MANUAL_CONTROL"
		s.speedLimit = s.profile.MaxSpeedKmh
		return
	}
	// Start cleanly from current speed or station dwell if near standstill
	s.legDistM = 0
	if s.speedKmh < 5.0 {
		s.speedKmh = 0
		s.targetSpeedKmh = 0
		s.dwellRemSec = stationDwellSec
		s.journeyPhase = "STATION_DWELL"
		s.speedLimit = 0
	} else {
		s.dwellRemSec = 0
		s.journeyPhase = "ACCELERATING"
		s.speedLimit = s.profile.CruiseSpeedKmh
		s.targetSpeedKmh = s.profile.CruiseSpeedKmh
	}
}

func (s *Simulator) AutoJourneyActive() bool {
	return s.autoJourney
}

func (s *Simulator) SpeedKmh() float64 {
	return s.speedKmh
}

func (s *Simulator) stepAutoJourney(dtSec float64) {
	if s.dwellRemSec > 0 {
		s.journeyPhase = "STATION_DWELL"
		s.targetSpeedKmh = 0
		s.speedLimit = 0
		s.dwellRemSec -= dtSec
		if s.dwellRemSec <= 0 {
			s.dwellRemSec = 0
			s.legDistM = 0
			s.journeyPhase = "ACCELERATING"
		}
		return
	}

	// Integrate distance along current station-to-station leg
	s.legDistM += (s.speedKmh / 3.6) * dtSec
	cruiseTarget := s.profile.CruiseSpeedKmh
	restrictTarget := math.Min(restrictedSpeedKmh, s.profile.MaxSpeedKmh*0.8)

	switch {
	case s.legDistM >= legLengthMeters-12.0:
		s.targetSpeedKmh = 0
		s.speedLimit = 30.0
		s.journeyPhase = "STATION_APPROACH"
		if s.speedKmh <= 0.5 {
			s.speedKmh = 0
			s.stationIdx = (s.stationIdx + 1) % len(corridorStations)
			s.legDistM = 0
			s.dwellRemSec = stationDwellSec
			s.journeyPhase = "STATION_DWELL"
			s.speedLimit = 0
		}
	case s.legDistM >= approachStartM:
		// ETCS parabolic service braking curve: v = sqrt(2 * a_svc * d_rem)
		remM := math.Max(0.0, legLengthMeters-s.legDistM)
		vTargetMPS := math.Sqrt(2.0 * 0.65 * remM)
		vTargetKmh := math.Min(restrictTarget, vTargetMPS*3.6)
		s.targetSpeedKmh = math.Max(0.0, vTargetKmh)
		s.speedLimit = math.Max(30.0, math.Round(vTargetKmh/10.0)*10.0)
		s.journeyPhase = "STATION_APPROACH"
	case s.legDistM >= restrictStartM:
		s.targetSpeedKmh = restrictTarget
		s.speedLimit = restrictTarget
		s.journeyPhase = "SPEED_RESTRICTION"
	default:
		s.targetSpeedKmh = cruiseTarget
		s.speedLimit = cruiseTarget
		if s.speedKmh < cruiseTarget-3.0 {
			s.journeyPhase = "ACCELERATING"
		} else {
			s.journeyPhase = "MAINLINE_CRUISE"
		}
	}
}

func (s *Simulator) Step(dtSec float64, emergencyBrake bool, activeClosureMs float64) protocol.BrakingPhysicsState {
	if emergencyBrake {
		if !s.inEmergency {
			s.inEmergency = true
			s.brakingElapsed = 0
		}
		if s.autoJourney {
			s.journeyPhase = "EMERGENCY_HALT"
		}
		s.brakingElapsed += dtSec
		if s.brakingElapsed >= s.profile.BrakeBuildUpSec && s.speedKmh > 0 {
			decelKmh := s.profile.EmergencyDecelMPS2 * 3.6 * dtSec
			s.speedKmh = math.Max(0, s.speedKmh-decelKmh)
		}
	} else {
		s.inEmergency = false
		s.brakingElapsed = 0
		if s.autoJourney {
			s.stepAutoJourney(dtSec)
		}
		diff := s.targetSpeedKmh - s.speedKmh
		accelMPS2 := 0.85
		decelMPS2 := 0.95
		if s.profile.Name == "HEAVY_FREIGHT" {
			accelMPS2 = 0.55
			decelMPS2 = 0.65
		}
		if math.Abs(diff) < 0.2 {
			s.speedKmh = s.targetSpeedKmh
		} else if diff > 0 {
			s.speedKmh = math.Min(s.targetSpeedKmh, s.speedKmh+accelMPS2*3.6*dtSec)
		} else {
			s.speedKmh = math.Max(s.targetSpeedKmh, s.speedKmh-decelMPS2*3.6*dtSec)
		}
	}

	vMPS := s.speedKmh / 3.6
	blindTravel := 0.0
	if activeClosureMs > 0 {
		blindTravel = vMPS * (activeClosureMs / 1000.0)
	}
	projected15s := vMPS * 1.5
	stoppingDist := 0.0
	estStopSec := 0.0
	if vMPS > 0.05 {
		stoppingDist = vMPS*s.profile.BrakeBuildUpSec + (vMPS*vMPS)/(2.0*s.profile.EmergencyDecelMPS2)
		estStopSec = s.profile.BrakeBuildUpSec + vMPS/s.profile.EmergencyDecelMPS2
	}

	curStation := corridorStations[s.stationIdx]
	nextStation := corridorStations[(s.stationIdx+1)%len(corridorStations)]
	distNextKm := math.Max(0.0, (legLengthMeters-s.legDistM)/1000.0)

	return protocol.BrakingPhysicsState{
		TrainProfile:         s.profile.Name,
		SpeedKmh:             math.Round(s.speedKmh*10) / 10,
		TargetSpeedKmh:       math.Round(s.targetSpeedKmh*10) / 10,
		EmergencyDecelMPS2:   s.profile.EmergencyDecelMPS2,
		BrakeBuildUpSec:      s.profile.BrakeBuildUpSec,
		BlindTravelMeters:    math.Round(blindTravel*10) / 10,
		Projected15sBlindM:   math.Round(projected15s*10) / 10,
		StoppingDistanceM:    math.Round(stoppingDist*10) / 10,
		EstimatedStopTimeSec: math.Round(estStopSec*10) / 10,
		AutoJourneyActive:    s.autoJourney,
		JourneyPhase:         s.journeyPhase,
		CurrentStation:       curStation,
		NextStation:          nextStation,
		DistanceToNextKm:     math.Round(distNextKm*100) / 100,
		SpeedLimitKmh:        math.Round(s.speedLimit*10) / 10,
	}
}
