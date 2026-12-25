package physics

import (
	"math"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
)

type TrainSpec struct {
	Name               string
	MaxSpeedKmh        float64
	EmergencyDecelMPS2 float64
	BrakeBuildUpSec    float64
}

var Profiles = map[string]TrainSpec{
	"REGIONAL_EMU": {
		Name:               "REGIONAL_EMU",
		MaxSpeedKmh:        160.0,
		EmergencyDecelMPS2: 1.25,
		BrakeBuildUpSec:    1.4,
	},
	"HIGHSPEED_ICE": {
		Name:               "HIGHSPEED_ICE",
		MaxSpeedKmh:        250.0,
		EmergencyDecelMPS2: 1.15,
		BrakeBuildUpSec:    1.8,
	},
	"HEAVY_FREIGHT": {
		Name:               "HEAVY_FREIGHT",
		MaxSpeedKmh:        100.0,
		EmergencyDecelMPS2: 0.65,
		BrakeBuildUpSec:    4.5,
	},
}

type Simulator struct {
	profile        TrainSpec
	speedKmh       float64
	targetSpeedKmh float64
	brakingElapsed float64
	inEmergency    bool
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
	}
}

func (s *Simulator) SetTargetSpeed(kmh float64) {
	s.targetSpeedKmh = math.Max(0, math.Min(s.profile.MaxSpeedKmh, kmh))
}

func (s *Simulator) SpeedKmh() float64 {
	return s.speedKmh
}

func (s *Simulator) Step(dtSec float64, emergencyBrake bool, activeClosureMs float64) protocol.BrakingPhysicsState {
	if emergencyBrake {
		if !s.inEmergency {
			s.inEmergency = true
			s.brakingElapsed = 0
		}
		s.brakingElapsed += dtSec
		if s.brakingElapsed >= s.profile.BrakeBuildUpSec && s.speedKmh > 0 {
			decelKmh := s.profile.EmergencyDecelMPS2 * 3.6 * dtSec
			s.speedKmh = math.Max(0, s.speedKmh-decelKmh)
		}
	} else {
		s.inEmergency = false
		s.brakingElapsed = 0
		diff := s.targetSpeedKmh - s.speedKmh
		if math.Abs(diff) < 0.2 {
			s.speedKmh = s.targetSpeedKmh
		} else if diff > 0 {
			s.speedKmh = math.Min(s.targetSpeedKmh, s.speedKmh+0.65*3.6*dtSec)
		} else {
			s.speedKmh = math.Max(s.targetSpeedKmh, s.speedKmh-0.85*3.6*dtSec)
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
	}
}
