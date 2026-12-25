import React, { useCallback, useEffect, useRef, useState } from "react";
import { Activity, Cpu, Database, Eye, Shield, SlidersHorizontal } from "lucide-react";
import { BrakingPhysicsHud } from "./components/BrakingPhysicsHud";
import { FatigueXaiPanel } from "./components/FatigueXaiPanel";
import { JruBlackBoxModal } from "./components/JruBlackBoxModal";
import { SifaPedalConsole } from "./components/SifaPedalConsole";
import { StressLabPanel, StressState } from "./components/StressLabPanel";
import { TelemetryWaveforms } from "./components/TelemetryWaveforms";
import { CabStateBroadcast, TraceSample } from "./types/cab";
import { sifaAudio } from "./utils/sifaAudio";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8080";
const WS_URL = import.meta.env.VITE_WS_URL || "ws://localhost:8080/ws/cab";

const INITIAL_CAB: CabStateBroadcast = {
  server_timestamp_ms: 0,
  jru_event_count: 0,
  sifa: {
    state: "STANDSTILL_SUPPRESSED",
    mode: "HOLD_AND_RELEASE",
    pedal_pressed: true,
    adaptive_limit_sec: 30,
    time_remaining_sec: 30,
    phase_duration_sec: 30,
    phase_progress_ratio: 0,
    sensor_online: false,
    fail_safe_degraded: true,
    trigger_reason: "CONNECTING",
    optical_lamp: false,
    acoustic_horn: false,
    emergency_brake: false,
  },
  physics: {
    train_profile: "REGIONAL_EMU",
    speed_kmh: 0,
    target_speed_kmh: 110,
    emergency_decel_mps2: 1.25,
    brake_buildup_sec: 1.4,
    blind_travel_meters: 0,
    projected_15s_blind_m: 0,
    stopping_distance_m: 0,
    estimated_stop_time_sec: 0,
  },
};

export default function App() {
  const [cab, setCab] = useState<CabStateBroadcast>(INITIAL_CAB);
  const [wsConnected, setWsConnected] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string>("");
  const [history, setHistory] = useState<TraceSample[]>([]);
  const [muted, setMuted] = useState(false);
  const [jruOpen, setJruOpen] = useState(false);
  const [viewMode, setViewMode] = useState<"AR_OVERLAY" | "CLAHE_SPLIT" | "PRIVACY_WIREFRAME">("PRIVACY_WIREFRAME");
  const [stress, setStress] = useState<StressState>({
    tunnel_blackout: false,
    bridge_strobe: false,
    sun_glare: false,
    cab_vibration_blur: false,
    camera_drop: false,
    force_clahe: false,
  });

  const wsRef = useRef<WebSocket | null>(null);
  const modeRef = useRef(cab.sifa.mode);
  modeRef.current = cab.sifa.mode;

  const sendCmd = useCallback((type: string, payload?: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type, payload }));
    }
  }, []);

  useEffect(() => {
    let alive = true;
    let timer: number | null = null;

    const connect = () => {
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => {
        if (alive) setWsConnected(true);
      };
      ws.onclose = () => {
        if (alive) {
          setWsConnected(false);
          timer = window.setTimeout(connect, 1200);
        }
      };
      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data) as CabStateBroadcast;
          setCab(data);
          if (data.perception?.frame_jpeg_b64) {
            setPreviewUrl(`data:image/jpeg;base64,${data.perception.frame_jpeg_b64}`);
          }
          sifaAudio.updateState(data.sifa.acoustic_horn, data.sifa.emergency_brake);

          setHistory((prev) => {
            const next: TraceSample = {
              timestamp_ms: data.server_timestamp_ms,
              near: data.perception?.aperture_fused ?? 1.0,
              perclos_p80: data.perception?.perclos_p80 ?? 0.0,
              fatigue_index: data.perception?.fatigue_index ?? 0.0,
              speed_kmh: data.physics.speed_kmh,
              sifa_state: data.sifa.state,
            };
            const arr = [...prev, next];
            return arr.length > 140 ? arr.slice(arr.length - 140) : arr;
          });
        } catch {
          // ignore malformed frame
        }
      };
    };

    connect();
    return () => {
      alive = false;
      if (timer !== null) window.clearTimeout(timer);
      wsRef.current?.close();
      sifaAudio.stop();
    };
  }, []);

  // Spacebar Sifa pedal listener
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code !== "Space" || e.repeat) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      e.preventDefault();
      sifaAudio.unlock();
      if (modeRef.current === "HOLD_AND_RELEASE") {
        sendCmd("PEDAL_DOWN");
      } else {
        sendCmd("SIFA_ACK");
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code !== "Space") return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      e.preventDefault();
      if (modeRef.current === "HOLD_AND_RELEASE") {
        sendCmd("PEDAL_UP");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [sendCmd]);

  const toggleStress = (key: keyof StressState) => {
    const next = { ...stress, [key]: !stress[key] };
    setStress(next);
    sendCmd("SET_STRESS", { [key]: next[key] });
  };

  const cycleViewMode = (mode: "AR_OVERLAY" | "CLAHE_SPLIT" | "PRIVACY_WIREFRAME") => {
    setViewMode(mode);
    sendCmd("SET_VIEW_MODE", { mode });
  };

  const perc = cab.perception;

  return (
    <div className="min-h-screen bg-etcs-bg text-slate-100 p-4 lg:p-5">
      {/* Header Bar */}
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-etcs-border bg-etcs-panel px-4 py-3 shadow-lg">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-cyan-950 border border-cyan-500/50">
            <Shield className="h-5 w-5 text-cyan-400" />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-wide text-white">
              RailVigil <span className="text-cyan-400 font-normal">// Cab DMI & Vital Digital Sifa</span>
            </h1>
            <p className="text-[11px] text-slate-400">
              Non-Vital MediaPipe CPU Perception + Deterministic Go UIC 641 Safety Kernel
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono ${
            wsConnected ? "border-emerald-600/60 bg-emerald-950/60 text-emerald-300" : "border-red-600 bg-red-950 text-red-300"
          }`}>
            <Activity className="h-3.5 w-3.5" />
            Go Vital: {wsConnected ? "ONLINE" : "OFFLINE"}
          </span>

          <span className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-cyan-300">
            <Cpu className="h-3.5 w-3.5" />
            {perc ? `${perc.latency.fps.toFixed(1)} FPS (${perc.latency.inference_ms.toFixed(1)}ms)` : "Waiting AI"}
          </span>

          <button
            onClick={() => sendCmd("START_CALIBRATION")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/60 bg-cyan-950/50 px-3 py-1 font-semibold text-cyan-200 hover:bg-cyan-900/60"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" /> Calibrate (8s)
          </button>

          <button
            onClick={() => setJruOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 font-semibold text-slate-200 hover:border-amber-400"
          >
            <Database className="h-3.5 w-3.5 text-amber-400" /> JRU ({cab.jru_event_count})
          </button>
        </div>
      </header>

      {/* Main 3-Column Industrial Cab Layout */}
      <main className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Cab Vision + Sifa Console */}
        <section className="lg:col-span-5 space-y-4">
          <div className="rounded-xl border border-etcs-border bg-etcs-panel p-3 shadow-lg">
            <div className="flex items-center justify-between mb-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Eye className="h-4 w-4 text-cyan-400" /> In-Cab Biometric Sensor
              </span>
              <div className="flex gap-1">
                {(["PRIVACY_WIREFRAME", "CLAHE_SPLIT", "AR_OVERLAY"] as const).map((m) => (
                  <button
                    key={m}
                    onClick={() => cycleViewMode(m)}
                    className={`rounded px-2 py-0.5 text-[10px] font-mono border ${
                      viewMode === m
                        ? "border-cyan-400 bg-cyan-950 text-cyan-200"
                        : "border-slate-700 bg-slate-900 text-slate-400"
                    }`}
                  >
                    {m === "PRIVACY_WIREFRAME" ? "Privacy" : m === "CLAHE_SPLIT" ? "CLAHE Split" : "AR Raw"}
                  </button>
                ))}
              </div>
            </div>

            <div className="relative aspect-[4/3] w-full overflow-hidden rounded-lg border border-slate-800 bg-[#060911] flex items-center justify-center">
              {previewUrl ? (
                <img src={previewUrl} alt="Cab Feed" className="h-full w-full object-contain" />
              ) : (
                <div className="text-center px-6 text-xs font-mono text-slate-500">
                  No video stream yet — start Python Worker with <span className="text-cyan-400">--ws-url ws://localhost:8080/ws/perception</span>.
                  <br />
                  (Go Vital Engine operates autonomously in Fail-Safe mode!)
                </div>
              )}

              {perc && (
                <div className="absolute top-2 left-2 flex flex-wrap gap-1.5 text-[10px] font-mono">
                  <span className="rounded bg-black/70 px-2 py-0.5 text-cyan-300 border border-slate-700">
                    Gaze: {perc.gaze_zone}
                  </span>
                  <span className="rounded bg-black/70 px-2 py-0.5 text-slate-200 border border-slate-700">
                    Eye: {perc.eye_state}
                  </span>
                  {perc.quality.clahe_active && (
                    <span className="rounded bg-emerald-950/90 px-2 py-0.5 text-emerald-300 border border-emerald-600">
                      NIGHT CLAHE
                    </span>
                  )}
                </div>
              )}
            </div>

            {perc && (
              <div className="mt-2 grid grid-cols-4 gap-2 text-center font-mono text-[11px]">
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">nEAR</div>
                  <div className="text-cyan-300 font-bold">{perc.aperture_fused.toFixed(2)}</div>
                </div>
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">Pitch</div>
                  <div className="text-slate-200">{perc.head_pose.rel_pitch_deg.toFixed(1)}°</div>
                </div>
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">Yaw</div>
                  <div className="text-slate-200">{perc.head_pose.rel_yaw_deg.toFixed(1)}°</div>
                </div>
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">Sensor</div>
                  <div className={perc.quality.health === "OK" ? "text-emerald-400" : "text-amber-300"}>
                    {perc.quality.health}
                  </div>
                </div>
              </div>
            )}
          </div>

          <SifaPedalConsole
            sifa={cab.sifa}
            speedKmh={cab.physics.speed_kmh}
            muted={muted}
            onToggleMute={() => {
              sifaAudio.unlock();
              const next = !muted;
              setMuted(next);
              sifaAudio.setMuted(next);
            }}
            onPedalDown={() => {
              sifaAudio.unlock();
              sendCmd("PEDAL_DOWN");
            }}
            onPedalUp={() => sendCmd("PEDAL_UP")}
            onAcknowledge={() => {
              sifaAudio.unlock();
              sendCmd("SIFA_ACK");
            }}
            onResetBrake={() => sendCmd("RESET_BRAKE")}
            onChangeMode={(mode) => sendCmd("SET_SIFA_MODE", { mode })}
          />
        </section>

        {/* Right: XAI Fatigue, Live Charts, Physics & Stress Lab */}
        <section className="lg:col-span-7 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <FatigueXaiPanel perception={perc} />
            <BrakingPhysicsHud
              physics={cab.physics}
              onSetSpeed={(speed_kmh) => sendCmd("SET_SPEED", { speed_kmh })}
              onSetProfile={(profile) => sendCmd("SET_TRAIN_PROFILE", { profile })}
            />
          </div>

          <TelemetryWaveforms history={history} />
          <StressLabPanel stress={stress} onToggle={toggleStress} />
        </section>
      </main>

      <JruBlackBoxModal apiBase={API_BASE} open={jruOpen} onClose={() => setJruOpen(false)} />
    </div>
  );
}