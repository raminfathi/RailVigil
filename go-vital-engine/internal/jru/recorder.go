package jru

import (
	"crypto/sha256"
	"database/sql"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"strings"
	"sync"

	_ "modernc.org/sqlite"

	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
)

const GenesisHash = "GENESIS_RAILVIGIL_JRU_V1"

type Recorder struct {
	mu          sync.Mutex
	db          *sql.DB
	lastHash    string
	eventCount  int64
	ringBuf     []protocol.TraceSample
	ringMaxSize int
}

func NewRecorder(dbPath string) (*Recorder, error) {
	db, err := sql.Open("sqlite", dbPath)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)

	if _, err := db.Exec(`
		PRAGMA journal_mode=WAL;
		PRAGMA busy_timeout=5000;
		CREATE TABLE IF NOT EXISTS jru_events (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			timestamp_ms INTEGER NOT NULL,
			event_type TEXT NOT NULL,
			sifa_state TEXT NOT NULL,
			train_profile TEXT NOT NULL,
			speed_kmh REAL NOT NULL,
			fatigue_index REAL NOT NULL,
			perclos_p80 REAL NOT NULL,
			blind_travel_m REAL NOT NULL,
			stopping_dist_m REAL NOT NULL,
			dominant_factor TEXT NOT NULL,
			pre_event_trace_json TEXT NOT NULL,
			snapshot_jpeg_b64 TEXT NOT NULL,
			prev_hash TEXT NOT NULL,
			record_hash TEXT NOT NULL
		);
		CREATE TABLE IF NOT EXISTS driver_profiles (
			driver_id TEXT PRIMARY KEY,
			ear_open REAL NOT NULL,
			ear_closed REAL NOT NULL,
			neutral_pitch_deg REAL NOT NULL,
			neutral_yaw_deg REAL NOT NULL,
			neutral_roll_deg REAL NOT NULL,
			updated_at_ms INTEGER NOT NULL
		);
	`); err != nil {
		db.Close()
		return nil, err
	}

	r := &Recorder{
		db:          db,
		lastHash:    GenesisHash,
		ringMaxSize: 200, // 10 seconds @ 20 Hz
	}

	var count int64
	if err := db.QueryRow(`SELECT COUNT(*) FROM jru_events`).Scan(&count); err == nil {
		r.eventCount = count
	}
	var lastH string
	if err := db.QueryRow(`SELECT record_hash FROM jru_events ORDER BY id DESC LIMIT 1`).Scan(&lastH); err == nil && lastH != "" {
		r.lastHash = lastH
	}
	return r, nil
}

func (r *Recorder) Close() error {
	return r.db.Close()
}

func (r *Recorder) Count() int64 {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.eventCount
}

func (r *Recorder) PushTraceSample(sample protocol.TraceSample) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.ringBuf = append(r.ringBuf, sample)
	if len(r.ringBuf) > r.ringMaxSize {
		r.ringBuf = r.ringBuf[len(r.ringBuf)-r.ringMaxSize:]
	}
}

func round2(v float64) float64 {
	return math.Round(v*100) / 100
}

func computeHash(prevHash string, ev protocol.JruEventRecord) string {
	canonical := fmt.Sprintf(
		"%s|%d|%s|%s|%s|%.2f|%.2f|%.2f|%.2f|%.2f|%s",
		prevHash,
		ev.TimestampMs,
		ev.EventType,
		ev.SifaState,
		ev.TrainProfile,
		round2(ev.SpeedKmh),
		round2(ev.FatigueIndex),
		round2(ev.PerclosP80),
		round2(ev.BlindTravelM),
		round2(ev.StoppingDistM),
		ev.DominantFactor,
	)
	sum := sha256.Sum256([]byte(canonical))
	return hex.EncodeToString(sum[:])
}

func (r *Recorder) RecordEvent(ev protocol.JruEventRecord) (protocol.JruEventRecord, error) {
	r.mu.Lock()
	defer r.mu.Unlock()

	ev.SpeedKmh = round2(ev.SpeedKmh)
	ev.FatigueIndex = round2(ev.FatigueIndex)
	ev.PerclosP80 = round2(ev.PerclosP80)
	ev.BlindTravelM = round2(ev.BlindTravelM)
	ev.StoppingDistM = round2(ev.StoppingDistM)

	if len(ev.PreEventTrace) == 0 && len(r.ringBuf) > 0 {
		ev.PreEventTrace = append([]protocol.TraceSample(nil), r.ringBuf...)
	}
	traceJSON, err := json.Marshal(ev.PreEventTrace)
	if err != nil {
		traceJSON = []byte("[]")
	}

	ev.PrevHash = r.lastHash
	ev.RecordHash = computeHash(ev.PrevHash, ev)

	res, err := r.db.Exec(
		`INSERT INTO jru_events (
			timestamp_ms, event_type, sifa_state, train_profile, speed_kmh,
			fatigue_index, perclos_p80, blind_travel_m, stopping_dist_m,
			dominant_factor, pre_event_trace_json, snapshot_jpeg_b64,
			prev_hash, record_hash
		) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
		ev.TimestampMs, ev.EventType, ev.SifaState, ev.TrainProfile, ev.SpeedKmh,
		ev.FatigueIndex, ev.PerclosP80, ev.BlindTravelM, ev.StoppingDistM,
		ev.DominantFactor, string(traceJSON), ev.SnapshotJpegB64,
		ev.PrevHash, ev.RecordHash,
	)
	if err != nil {
		return ev, err
	}
	id, _ := res.LastInsertId()
	ev.ID = id
	r.lastHash = ev.RecordHash
	r.eventCount++
	return ev, nil
}

func (r *Recorder) ListEvents(limit int) ([]protocol.JruEventRecord, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if limit <= 0 {
		limit = 100
	}
	rows, err := r.db.Query(
		`SELECT id, timestamp_ms, event_type, sifa_state, train_profile, speed_kmh,
		        fatigue_index, perclos_p80, blind_travel_m, stopping_dist_m,
		        dominant_factor, pre_event_trace_json, snapshot_jpeg_b64,
		        prev_hash, record_hash
		 FROM jru_events ORDER BY id DESC LIMIT ?`, limit,
	)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	out := make([]protocol.JruEventRecord, 0)
	for rows.Next() {
		var ev protocol.JruEventRecord
		var traceStr string
		if err := rows.Scan(
			&ev.ID, &ev.TimestampMs, &ev.EventType, &ev.SifaState, &ev.TrainProfile,
			&ev.SpeedKmh, &ev.FatigueIndex, &ev.PerclosP80, &ev.BlindTravelM,
			&ev.StoppingDistM, &ev.DominantFactor, &traceStr, &ev.SnapshotJpegB64,
			&ev.PrevHash, &ev.RecordHash,
		); err != nil {
			return nil, err
		}
		_ = json.Unmarshal([]byte(traceStr), &ev.PreEventTrace)
		out = append(out, ev)
	}
	return out, rows.Err()
}

type ChainVerifyResult struct {
	Valid         bool  `json:"valid"`
	TotalRecords  int   `json:"total_records"`
	FirstBrokenID int64 `json:"first_broken_id"`
}

func (r *Recorder) VerifyChain() (ChainVerifyResult, error) {
	r.mu.Lock()
	defer r.mu.Unlock()

	rows, err := r.db.Query(
		`SELECT id, timestamp_ms, event_type, sifa_state, train_profile, speed_kmh,
		        fatigue_index, perclos_p80, blind_travel_m, stopping_dist_m,
		        dominant_factor, prev_hash, record_hash
		 FROM jru_events ORDER BY id ASC`,
	)
	if err != nil {
		return ChainVerifyResult{}, err
	}
	defer rows.Close()

	expectedPrev := GenesisHash
	count := 0
	for rows.Next() {
		var ev protocol.JruEventRecord
		if err := rows.Scan(
			&ev.ID, &ev.TimestampMs, &ev.EventType, &ev.SifaState, &ev.TrainProfile,
			&ev.SpeedKmh, &ev.FatigueIndex, &ev.PerclosP80, &ev.BlindTravelM,
			&ev.StoppingDistM, &ev.DominantFactor, &ev.PrevHash, &ev.RecordHash,
		); err != nil {
			return ChainVerifyResult{}, err
		}
		count++
		if ev.PrevHash != expectedPrev {
			return ChainVerifyResult{Valid: false, TotalRecords: count, FirstBrokenID: ev.ID}, nil
		}
		if computeHash(ev.PrevHash, ev) != ev.RecordHash {
			return ChainVerifyResult{Valid: false, TotalRecords: count, FirstBrokenID: ev.ID}, nil
		}
		expectedPrev = ev.RecordHash
	}
	return ChainVerifyResult{Valid: true, TotalRecords: count, FirstBrokenID: 0}, rows.Err()
}

func (r *Recorder) ExportCSV() (string, error) {
	events, err := r.ListEvents(1000)
	if err != nil {
		return "", err
	}
	var sb strings.Builder
	w := csv.NewWriter(&sb)
	_ = w.Write([]string{
		"id", "timestamp_ms", "event_type", "sifa_state", "train_profile",
		"speed_kmh", "fatigue_index", "perclos_p80", "blind_travel_m",
		"stopping_dist_m", "dominant_factor", "prev_hash", "record_hash",
	})
	for _, ev := range events {
		_ = w.Write([]string{
			fmt.Sprintf("%d", ev.ID),
			fmt.Sprintf("%d", ev.TimestampMs),
			ev.EventType,
			ev.SifaState,
			ev.TrainProfile,
			fmt.Sprintf("%.2f", ev.SpeedKmh),
			fmt.Sprintf("%.2f", ev.FatigueIndex),
			fmt.Sprintf("%.2f", ev.PerclosP80),
			fmt.Sprintf("%.2f", ev.BlindTravelM),
			fmt.Sprintf("%.2f", ev.StoppingDistM),
			ev.DominantFactor,
			ev.PrevHash,
			ev.RecordHash,
		})
	}
	w.Flush()
	return sb.String(), w.Error()
}

func (r *Recorder) UpsertDriverProfile(p protocol.DriverProfileRecord) error {
	r.mu.Lock()
	defer r.mu.Unlock()
	_, err := r.db.Exec(
		`INSERT INTO driver_profiles (
			driver_id, ear_open, ear_closed, neutral_pitch_deg,
			neutral_yaw_deg, neutral_roll_deg, updated_at_ms
		) VALUES (?, ?, ?, ?, ?, ?, ?)
		ON CONFLICT(driver_id) DO UPDATE SET
			ear_open=excluded.ear_open,
			ear_closed=excluded.ear_closed,
			neutral_pitch_deg=excluded.neutral_pitch_deg,
			neutral_yaw_deg=excluded.neutral_yaw_deg,
			neutral_roll_deg=excluded.neutral_roll_deg,
			updated_at_ms=excluded.updated_at_ms`,
		p.DriverID, p.EarOpen, p.EarClosed, p.NeutralPitchDeg,
		p.NeutralYawDeg, p.NeutralRollDeg, p.UpdatedAtMs,
	)
	return err
}

func (r *Recorder) ListDriverProfiles() ([]protocol.DriverProfileRecord, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	rows, err := r.db.Query(
		`SELECT driver_id, ear_open, ear_closed, neutral_pitch_deg,
		        neutral_yaw_deg, neutral_roll_deg, updated_at_ms
		 FROM driver_profiles ORDER BY updated_at_ms DESC`,
	)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := make([]protocol.DriverProfileRecord, 0)
	for rows.Next() {
		var p protocol.DriverProfileRecord
		if err := rows.Scan(
			&p.DriverID, &p.EarOpen, &p.EarClosed, &p.NeutralPitchDeg,
			&p.NeutralYawDeg, &p.NeutralRollDeg, &p.UpdatedAtMs,
		); err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}
