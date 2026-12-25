package sifa

import (
	"math"
	"time"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
)

const (
	StateStandstillSuppressed = "STANDSTILL_SUPPRESSED"
	StateVigilant             = "VIGILANT"
	StateOpticalPreWarning    = "OPTICAL_PRE_WARNING"
	StateAcousticAlarm        = "ACOUSTIC_SIFA_ALARM"
	StatePenaltyBrake         = "PENALTY_EMERGENCY_BRAKE"

	ModeHoldAndRelease    = "HOLD_AND_RELEASE"
	ModeAcknowledgeToggle = "ACKNOWLEDGE_TOGGLE"
)

type Config struct {
	MinActiveSpeedKmh float64
	BaseHoldLimitSec  float64
	SlumpGraceSec     float64
	OpticalWarnSec    float64
	AcousticAlarmSec  float64
	WatchdogTimeout   time.Duration
}

func DefaultConfig() Config {
	return Config{
		MinActiveSpeedKmh: 5.0,
		BaseHoldLimitSec:  30.0,
		SlumpGraceSec:     2.5,
		OpticalWarnSec:    2.5,
		AcousticAlarmSec:  2.5,
		WatchdogTimeout:   1500 * time.Millisecond,
	}
}

type TelemetrySummary struct {
	Seen             bool
	LastReceivedAt   time.Time
	Health           string
	FatigueIndex     float64
	MicrosleepActive bool
	ActiveClosureMs  float64
	DistractionSec   float64
}

type Engine struct {
	cfg            Config
	mode           string
	state          string
	pedalPressed   bool
	releasedSeen   bool
	phaseStartedAt time.Time
	unpressedAt    time.Time
	triggerReason  string
}

func NewEngine(cfg Config) *Engine {
	now := time.Now()
	return &Engine{
		cfg:            cfg,
		mode:           ModeHoldAndRelease,
		state:          StateStandstillSuppressed,
		pedalPressed:   true,
		phaseStartedAt: now,
		unpressedAt:    now,
		triggerReason:  "NORMAL",
	}
}

func (e *Engine) SetMode(mode string, now time.Time) {
	if mode != ModeHoldAndRelease && mode != ModeAcknowledgeToggle {
		return
	}
	e.mode = mode
	if e.state != StatePenaltyBrake {
		e.phaseStartedAt = now
		e.unpressedAt = now
	}
}

func (e *Engine) SetPedalPressed(pressed bool, now time.Time) {
	if e.pedalPressed == pressed {
		return
	}
	e.pedalPressed = pressed
	if !pressed {
		e.releasedSeen = true
		e.unpressedAt = now
		return
	}
	// Pedal depressed after a release -> valid UIC 641 Hold-and-Release reset cycle
	if e.mode == ModeHoldAndRelease && e.releasedSeen && e.state != StatePenaltyBrake {
		e.releasedSeen = false
		if e.state == StateOpticalPreWarning || e.state == StateAcousticAlarm || e.state == StateVigilant {
			e.state = StateVigilant
			e.phaseStartedAt = now
			e.triggerReason = "PEDAL_CYCLE_RESET"
		}
	}
}

func (e *Engine) Acknowledge(now time.Time, microsleepActive bool) bool {
	if e.state == StatePenaltyBrake || microsleepActive {
		return false
	}
	e.state = StateVigilant
	e.phaseStartedAt = now
	e.unpressedAt = now
	e.releasedSeen = false
	e.triggerReason = "MANUAL_ACK"
	return true
}

func (e *Engine) ResetEmergencyBrake(speedKmh float64, now time.Time) bool {
	if e.state != StatePenaltyBrake {
		return true
	}
	// Emergency brake stays latched until train is at standstill
	if speedKmh > 0.5 {
		return false
	}
	e.state = StateStandstillSuppressed
	e.phaseStartedAt = now
	e.unpressedAt = now
	e.releasedSeen = false
	e.triggerReason = "BRAKE_RESET_AT_STANDSTILL"
	return true
}

func (e *Engine) ComputeAdaptiveLimit(fatigue float64, speedKmh float64, failSafe bool) float64 {
	if failSafe {
		return e.cfg.BaseHoldLimitSec
	}
	limit := e.cfg.BaseHoldLimitSec
	switch {
	case fatigue >= 75:
		limit = 9.0
	case fatigue >= 50:
		limit = 14.0
	case fatigue >= 25:
		limit = 22.0
	default:
		limit = e.cfg.BaseHoldLimitSec
	}
	if speedKmh >= 160.0 {
		limit *= 0.80
	} else if speedKmh >= 120.0 {
		limit *= 0.90
	}
	return math.Max(7.0, math.Round(limit*10)/10)
}

type StepResult struct {
	Status       protocol.SifaStatus
	StateChanged bool
	Previous     string
}

func (e *Engine) Step(now time.Time, speedKmh float64, tel TelemetrySummary) StepResult {
	prevState := e.state

	sensorOnline := tel.Seen &&
		now.Sub(tel.LastReceivedAt) <= e.cfg.WatchdogTimeout &&
		(tel.Health == "OK" || tel.Health == "LOW_LIGHT_CLAHE")
	failSafe := !sensorOnline

	adaptiveLimit := e.ComputeAdaptiveLimit(tel.FatigueIndex, speedKmh, failSafe)

	// 1. Latched emergency brake stays active regardless of speed drop until manual reset
	if e.state == StatePenaltyBrake {
		return StepResult{
			Status: e.buildStatus(adaptiveLimit, 1.0, 0.0, 1.0, sensorOnline, failSafe),
		}
	}

	// 2. Standstill Suppression (< 5 km/h)
	if speedKmh < e.cfg.MinActiveSpeedKmh {
		e.state = StateStandstillSuppressed
		e.phaseStartedAt = now
		e.unpressedAt = now
		e.triggerReason = "STANDSTILL"
		return StepResult{
			Status:       e.buildStatus(adaptiveLimit, adaptiveLimit, adaptiveLimit, 0.0, sensorOnline, failSafe),
			StateChanged: prevState != e.state,
			Previous:     prevState,
		}
	}

	if e.state == StateStandstillSuppressed {
		e.state = StateVigilant
		e.phaseStartedAt = now
		e.unpressedAt = now
		e.triggerReason = "DEPARTURE_MONITORING"
	}

	// 3. Acute biometric hazard escalation (only when perception sensor is healthy)
	acuteTriggered := false
	if sensorOnline {
		if tel.MicrosleepActive {
			acuteTriggered = true
			if tel.ActiveClosureMs >= 1600 && e.state == StateVigilant {
				e.state = StateAcousticAlarm
				e.phaseStartedAt = now
				e.triggerReason = "SEVERE_MICROSLEEP"
			} else if e.state == StateVigilant {
				e.state = StateOpticalPreWarning
				e.phaseStartedAt = now
				e.triggerReason = "MICROSLEEP_DETECTED"
			}
		} else if tel.FatigueIndex >= 85.0 && tel.DistractionSec >= 3.0 && e.state == StateVigilant {
			acuteTriggered = true
			e.state = StateOpticalPreWarning
			e.phaseStartedAt = now
			e.triggerReason = "FATIGUE_DISTRACTION_COUPLED"
		}
	}

	elapsed := now.Sub(e.phaseStartedAt).Seconds()
	var remaining, phaseDur float64

	switch e.state {
	case StateVigilant:
		if !acuteTriggered {
			if e.mode == ModeHoldAndRelease && !e.pedalPressed {
				slumpElapsed := now.Sub(e.unpressedAt).Seconds()
				phaseDur = e.cfg.SlumpGraceSec
				remaining = math.Max(0, phaseDur-slumpElapsed)
				if slumpElapsed >= e.cfg.SlumpGraceSec {
					e.state = StateOpticalPreWarning
					e.phaseStartedAt = now
					e.triggerReason = "PEDAL_UNPRESSED_WHILE_MOVING"
				}
			} else {
				phaseDur = adaptiveLimit
				remaining = math.Max(0, adaptiveLimit-elapsed)
				if elapsed >= adaptiveLimit {
					e.state = StateOpticalPreWarning
					e.phaseStartedAt = now
					if failSafe {
						e.triggerReason = "FAILSAFE_HOLD_TIMEOUT"
					} else {
						e.triggerReason = "ADAPTIVE_HOLD_TIMEOUT"
					}
				}
			}
		}

	case StateOpticalPreWarning:
		phaseDur = e.cfg.OpticalWarnSec
		remaining = math.Max(0, phaseDur-elapsed)
		if elapsed >= e.cfg.OpticalWarnSec {
			e.state = StateAcousticAlarm
			e.phaseStartedAt = now
		}

	case StateAcousticAlarm:
		phaseDur = e.cfg.AcousticAlarmSec
		remaining = math.Max(0, phaseDur-elapsed)
		if elapsed >= e.cfg.AcousticAlarmSec {
			e.state = StatePenaltyBrake
			e.phaseStartedAt = now
		}
	}

	if e.state != prevState {
		switch e.state {
		case StateOpticalPreWarning:
			phaseDur = e.cfg.OpticalWarnSec
			remaining = phaseDur
		case StateAcousticAlarm:
			phaseDur = e.cfg.AcousticAlarmSec
			remaining = phaseDur
		case StatePenaltyBrake:
			phaseDur = 1.0
			remaining = 0.0
		}
	}

	progress := 0.0
	if phaseDur > 0 {
		progress = math.Min(1.0, math.Max(0.0, 1.0-(remaining/phaseDur)))
	}

	return StepResult{
		Status:       e.buildStatus(adaptiveLimit, phaseDur, remaining, progress, sensorOnline, failSafe),
		StateChanged: prevState != e.state,
		Previous:     prevState,
	}
}

func (e *Engine) buildStatus(
	adaptiveLimit, phaseDur, remaining, progress float64,
	sensorOnline, failSafe bool,
) protocol.SifaStatus {
	return protocol.SifaStatus{
		State:              e.state,
		Mode:               e.mode,
		PedalPressed:       e.pedalPressed,
		AdaptiveLimitSec:   adaptiveLimit,
		TimeRemainingSec:   math.Round(remaining*100) / 100,
		PhaseDurationSec:   math.Round(phaseDur*100) / 100,
		PhaseProgressRatio: math.Round(progress*1000) / 1000,
		SensorOnline:       sensorOnline,
		FailSafeDegraded:   failSafe,
		TriggerReason:      e.triggerReason,
		OpticalLamp:        e.state == StateOpticalPreWarning || e.state == StateAcousticAlarm || e.state == StatePenaltyBrake,
		AcousticHorn:       e.state == StateAcousticAlarm,
		EmergencyBrake:     e.state == StatePenaltyBrake,
	}
}
