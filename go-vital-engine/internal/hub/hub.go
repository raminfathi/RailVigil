package hub

import (
	"encoding/json"
	"log"
	"sync"
	"time"

	"github.com/gofiber/contrib/websocket"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/dispatcher"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/jru"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/physics"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/sifa"
)

type Client struct {
	Conn *websocket.Conn
	Send chan []byte
}

type Hub struct {
	mu               sync.RWMutex
	cabClients       map[*Client]bool
	pyWorkers        map[*Client]bool
	sifaEng          *sifa.Engine
	physSim          *physics.Simulator
	jruRec           *jru.Recorder
	dispatcher       *dispatcher.Dispatcher
	latestPerc       *protocol.PerceptionInput
	latestSifa       protocol.SifaStatus
	latestPhysics    protocol.BrakingPhysicsState
	lastSnapshotB64  string
	lastBroadcastSeq int64
	telSeen          bool
	lastPercTime     time.Time
	lastMicroEvt     time.Time
	lastNodEvt       time.Time
}

func New(sifaEng *sifa.Engine, physSim *physics.Simulator, jruRec *jru.Recorder, disp *dispatcher.Dispatcher) *Hub {
	return &Hub{
		cabClients:       make(map[*Client]bool),
		pyWorkers:        make(map[*Client]bool),
		sifaEng:          sifaEng,
		physSim:          physSim,
		jruRec:           jruRec,
		dispatcher:       disp,
		lastBroadcastSeq: -1,
	}
}

func (h *Hub) RunLoop(stop <-chan struct{}) {
	ticker := time.NewTicker(50 * time.Millisecond) // 20 Hz Vital Safety & Physics Cycle
	defer ticker.Stop()

	for {
		select {
		case <-stop:
			return
		case now := <-ticker.C:
			h.tick(now)
		}
	}
}

func (h *Hub) tick(now time.Time) {
	h.mu.Lock()
	var tel sifa.TelemetrySummary
	tel.Seen = h.telSeen
	tel.LastReceivedAt = h.lastPercTime
	var percCopy *protocol.PerceptionInput

	if h.latestPerc != nil {
		cp := *h.latestPerc
		if cp.Seq == h.lastBroadcastSeq {
			cp.FrameJpegB64 = ""
		} else {
			h.lastBroadcastSeq = cp.Seq
		}
		percCopy = &cp
		tel.Health = cp.Quality.Health
		tel.FatigueIndex = cp.FatigueIndex
		tel.MicrosleepActive = cp.MicrosleepActive
		tel.ActiveClosureMs = cp.ActiveClosureMs
		tel.DistractionSec = cp.DistractionDurationS
	}

	speedBefore := h.physSim.SpeedKmh()
	sifaRes := h.sifaEng.Step(now, speedBefore, tel)

	activeClosureMs := 0.0
	if percCopy != nil && percCopy.MicrosleepActive {
		activeClosureMs = percCopy.ActiveClosureMs
	}
	physState := h.physSim.Step(0.05, sifaRes.Status.EmergencyBrake, activeClosureMs)

	near := 1.0
	perclos := 0.0
	fatigue := 0.0
	dom := "NONE"
	if percCopy != nil {
		near = percCopy.ApertureFused
		perclos = percCopy.PerclosP80
		fatigue = percCopy.FatigueIndex
		dom = percCopy.XAI.DominantFactor
	}

	h.jruRec.PushTraceSample(protocol.TraceSample{
		TimestampMs:  now.UnixMilli(),
		Near:         near,
		PerclosP80:   perclos,
		FatigueIndex: fatigue,
		SpeedKmh:     physState.SpeedKmh,
		SifaState:    sifaRes.Status.State,
	})

	var eventsToLog []string
	if sifaRes.StateChanged {
		switch sifaRes.Status.State {
		case sifa.StateAcousticAlarm, sifa.StatePenaltyBrake:
			eventsToLog = append(eventsToLog, sifaRes.Status.State)
		}
	}
	if percCopy != nil && sifaRes.Status.SensorOnline {
		if percCopy.MicrosleepActive && now.Sub(h.lastMicroEvt) > 4*time.Second {
			h.lastMicroEvt = now
			eventsToLog = append(eventsToLog, "MICROSLEEP_EVENT")
		}
		if percCopy.HeadNodDetected && now.Sub(h.lastNodEvt) > 4*time.Second {
			h.lastNodEvt = now
			eventsToLog = append(eventsToLog, "HEAD_NOD_EVENT")
		}
	}

	for _, evType := range eventsToLog {
		saved, err := h.jruRec.RecordEvent(protocol.JruEventRecord{
			TimestampMs:     now.UnixMilli(),
			EventType:       evType,
			SifaState:       sifaRes.Status.State,
			TrainProfile:    physState.TrainProfile,
			SpeedKmh:        physState.SpeedKmh,
			FatigueIndex:    fatigue,
			PerclosP80:      perclos,
			BlindTravelM:    physState.BlindTravelMeters,
			StoppingDistM:   physState.StoppingDistanceM,
			DominantFactor:  dom,
			SnapshotJpegB64: h.lastSnapshotB64,
		})
		if err == nil && (evType == sifa.StateAcousticAlarm || evType == sifa.StatePenaltyBrake) {
			h.dispatcher.DispatchAsync(saved)
		}
	}

	h.latestSifa = sifaRes.Status
	h.latestPhysics = physState

	broadcast := protocol.CabStateBroadcast{
		ServerTimestampMs: now.UnixMilli(),
		Sifa:              sifaRes.Status,
		Physics:           physState,
		Perception:        percCopy,
		JruEventCount:     h.jruRec.Count(),
	}

	payload, err := json.Marshal(broadcast)
	if err == nil {
		for client := range h.cabClients {
			select {
			case client.Send <- payload:
			default:
			}
		}
	}
	h.mu.Unlock()
}

func (h *Hub) HandleCabWS(c *websocket.Conn) {
	client := &Client{Conn: c, Send: make(chan []byte, 8)}
	h.mu.Lock()
	h.cabClients[client] = true
	h.mu.Unlock()

	defer func() {
		h.mu.Lock()
		delete(h.cabClients, client)
		h.mu.Unlock()
		close(client.Send)
		_ = c.Close()
	}()

	go func() {
		for msg := range client.Send {
			if err := c.WriteMessage(websocket.TextMessage, msg); err != nil {
				return
			}
		}
	}()

	for {
		_, msg, err := c.ReadMessage()
		if err != nil {
			return
		}
		var cmd protocol.CabCommand
		if err := json.Unmarshal(msg, &cmd); err != nil {
			continue
		}
		h.processCabCommand(cmd, msg)
	}
}

func (h *Hub) HandlePerceptionWS(c *websocket.Conn) {
	worker := &Client{Conn: c, Send: make(chan []byte, 8)}
	h.mu.Lock()
	h.pyWorkers[worker] = true
	h.mu.Unlock()

	defer func() {
		h.mu.Lock()
		delete(h.pyWorkers, worker)
		h.mu.Unlock()
		close(worker.Send)
		_ = c.Close()
	}()

	go func() {
		for msg := range worker.Send {
			if err := c.WriteMessage(websocket.TextMessage, msg); err != nil {
				return
			}
		}
	}()

	for {
		_, msg, err := c.ReadMessage()
		if err != nil {
			return
		}
		var pkt protocol.PerceptionInput
		if err := json.Unmarshal(msg, &pkt); err != nil {
			log.Printf("[WARN] invalid perception JSON: %v", err)
			continue
		}
		h.mu.Lock()
		h.latestPerc = &pkt
		if pkt.FrameJpegB64 != "" {
			h.lastSnapshotB64 = pkt.FrameJpegB64
		}
		h.telSeen = true
		h.lastPercTime = time.Now()
		h.mu.Unlock()
	}
}

func (h *Hub) processCabCommand(cmd protocol.CabCommand, raw []byte) {
	now := time.Now()
	h.mu.Lock()
	defer h.mu.Unlock()

	switch cmd.Type {
	case "PEDAL_DOWN":
		h.sifaEng.SetPedalPressed(true, now)
	case "PEDAL_UP":
		h.sifaEng.SetPedalPressed(false, now)
	case "SIFA_ACK":
		micro := h.latestPerc != nil && h.latestPerc.MicrosleepActive
		h.sifaEng.Acknowledge(now, micro)
	case "RESET_BRAKE":
		if h.sifaEng.ResetEmergencyBrake(h.physSim.SpeedKmh(), now) {
			_, _ = h.jruRec.RecordEvent(protocol.JruEventRecord{
				TimestampMs:    now.UnixMilli(),
				EventType:      "BRAKE_RESET",
				SifaState:      sifa.StateStandstillSuppressed,
				TrainProfile:   h.physSim.ProfileName(),
				SpeedKmh:       h.physSim.SpeedKmh(),
				DominantFactor: "DRIVER_RESET",
			})
		}
	case "SET_SIFA_MODE":
		if m, ok := cmd.Payload["mode"].(string); ok {
			h.sifaEng.SetMode(m, now)
		}
	case "SET_SPEED":
		if sp, ok := cmd.Payload["speed_kmh"].(float64); ok {
			h.physSim.SetTargetSpeed(sp)
		}
	case "SET_TRAIN_PROFILE":
		if p, ok := cmd.Payload["profile"].(string); ok {
			h.physSim.SetProfile(p)
		}
	case "SET_AUTO_JOURNEY":
		if enabled, ok := cmd.Payload["enabled"].(bool); ok {
			h.physSim.SetAutoJourney(enabled)
		}
	case "SET_STRESS", "START_CALIBRATION", "SET_VIEW_MODE", "SET_DRIVER_ID":
		for w := range h.pyWorkers {
			select {
			case w.Send <- raw:
			default:
			}
		}
	}
}
