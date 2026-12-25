package dispatcher

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"sync"
	"time"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
)

type Dispatcher struct {
	webhookURL   string
	tgToken      string
	tgChatID     string
	client       *http.Client
	mu           sync.Mutex
	lastSentByEv map[string]time.Time
	cooldown     time.Duration
}

func NewFromEnv() *Dispatcher {
	return &Dispatcher{
		webhookURL:   os.Getenv("RAILVIGIL_WEBHOOK_URL"),
		tgToken:      os.Getenv("RAILVIGIL_TELEGRAM_BOT_TOKEN"),
		tgChatID:     os.Getenv("RAILVIGIL_TELEGRAM_CHAT_ID"),
		client:       &http.Client{Timeout: 4 * time.Second},
		lastSentByEv: make(map[string]time.Time),
		cooldown:     15 * time.Second,
	}
}

func (d *Dispatcher) DispatchAsync(ev protocol.JruEventRecord) {
	if d.webhookURL == "" && (d.tgToken == "" || d.tgChatID == "") {
		return
	}

	d.mu.Lock()
	if last, ok := d.lastSentByEv[ev.EventType]; ok && time.Since(last) < d.cooldown {
		d.mu.Unlock()
		return
	}
	d.lastSentByEv[ev.EventType] = time.Now()
	d.mu.Unlock()

	go func() {
		if d.webhookURL != "" {
			body, err := json.Marshal(map[string]interface{}{
				"service":         "RailVigil",
				"event_type":      ev.EventType,
				"sifa_state":      ev.SifaState,
				"train_profile":   ev.TrainProfile,
				"speed_kmh":       ev.SpeedKmh,
				"fatigue_index":   ev.FatigueIndex,
				"blind_travel_m":  ev.BlindTravelM,
				"stopping_dist_m": ev.StoppingDistM,
				"dominant_factor": ev.DominantFactor,
				"record_hash":     ev.RecordHash,
			})
			if err == nil {
				_, _ = d.client.Post(d.webhookURL, "application/json", bytes.NewReader(body))
			}
		}
		if d.tgToken != "" && d.tgChatID != "" {
			shortHash := ev.RecordHash
			if len(shortHash) > 12 {
				shortHash = shortHash[:12]
			}
			msg := fmt.Sprintf(
				"RailVigil OCC Alert: %s\nTrain: %s (%.1f km/h)\nFatigue: %.1f | Blind: %.1fm | StopDist: %.0fm\nHash: %s",
				ev.EventType, ev.TrainProfile, ev.SpeedKmh, ev.FatigueIndex,
				ev.BlindTravelM, ev.StoppingDistM, shortHash,
			)
			payload, _ := json.Marshal(map[string]string{
				"chat_id": d.tgChatID,
				"text":    msg,
			})
			url := fmt.Sprintf("https://api.telegram.org/bot%s/sendMessage", d.tgToken)
			_, _ = d.client.Post(url, "application/json", bytes.NewReader(payload))
		}
	}()
}
