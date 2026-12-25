import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Cpu,
  Database,
  Eye,
  Shield,
  SlidersHorizontal,
  UserCheck,
} from "lucide-react";
import { BrakingPhysicsHud } from "./components/BrakingPhysicsHud";
import { FatigueXaiPanel } from "./components/FatigueXaiPanel";
import { GazeZoneRadar } from "./components/GazeZoneRadar";
import { JruBlackBoxModal } from "./components/JruBlackBoxModal";
import { LatencyBreakdownBar } from "./components/LatencyBreakdownBar";
import { SifaPedalConsole } from "./components/SifaPedalConsole";
import { StressLabPanel, StressState } from "./components/StressLabPanel";
import { TelemetryWaveforms } from "./components/TelemetryWaveforms";
import { CabStateBroadcast, DriverProfileRecord, TraceSample } from "./types/cab";
import { sifaAudio } from "./utils/sifaAudio";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";
const WS_URL =
  import.meta.env.VITE_WS_URL ||
  `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/cab`;

const PRESET_DRIVERS = ["default_driver", "driver_01", "driver_02"];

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
    auto_journey_active: false,
    journey_phase: "MANUAL_CONTROL",
    current_station: "Central Terminal",
    next_station: "River Bridge",
    distance_to_next_km: 1.8,
    speed_limit_kmh: 160,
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
  const [profiles, setProfiles] = useState<DriverProfileRecord[]>([]);
  const [selectedDriver, setSelectedDriver] = useState<string>("default_driver");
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
  const prevCalStageRef = useRef<string>("IDLE");
  modeRef.current = cab.sifa.mode;

  const sendCmd = useCallback((type: string, payload?: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type, payload }));
    }
  }, []);

  const fetchProfiles = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/profiles`);
      const data = (await res.json()) as DriverProfileRecord[];
      if (Array.isArray(data)) {
        setProfiles(data);
      }
    } catch {
      // ignore offline fetch
    }
  }, []);

  useEffect(() => {
    void fetchProfiles();
  }, [fetchProfiles]);

  useEffect(() => {
    let alive = true;
    let timer: number | null = null;

    const connect = () => {
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => {
        if (alive) {
          setWsConnected(true);
          void fetchProfiles();
        }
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
          if (data.perception?.driver_id) {
            setSelectedDriver(data.perception.driver_id);
          }
          const stage = data.perception?.calibration_stage ?? "IDLE";
          if (prevCalStageRef.current !== "COMPLETE" && stage === "COMPLETE") {
            window.setTimeout(() => void fetchProfiles(), 400);
          }
          prevCalStageRef.current = stage;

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
  }, [fetchProfiles]);

  // Spacebar Sifa pedal listener (focus-trap safe: blurs buttons/selects/sliders automatically)
  useEffect(() => {
    const isTextEntry = (el: HTMLElement | null): boolean => {
      if (!el) return false;
      if (el.tagName === "TEXTAREA") return true;
      if (el.tagName === "INPUT") {
        const t = (el as HTMLInputElement).type;
        return t === "text" || t === "search" || t === "email" || t === "password";
      }
      return false;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code !== "Space" || e.repeat) return;
      const target = e.target as HTMLElement | null;
      if (isTextEntry(target)) return;
      if (document.activeElement instanceof HTMLElement && document.activeElement !== document.body) {
        document.activeElement.blur();
      }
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
      if (isTextEntry(e.target as HTMLElement | null)) return;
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

  const handleSelectDriver = (driverId: string) => {
    setSelectedDriver(driverId);
    sendCmd("SET_DRIVER_ID", { driver_id: driverId });
  };

  const perc = cab.perception;
  const calStage = perc?.calibration_stage ?? "IDLE";
  const calActive = calStage === "LOOK_STRAIGHT_OPEN" || calStage === "CLOSE_EYES_BASELINE";
  const calPct = Math.round((perc?.calibration_progress ?? 0) * 100);

  // Merge preset driver IDs with persisted SQLite calibrated profiles
  const profileMap = new Map<string, DriverProfileRecord>();
  profiles.forEach((p) => profileMap.set(p.driver_id, p));
  const driverIds = Array.from(new Set([selectedDriver, ...PRESET_DRIVERS, ...profiles.map((p) => p.driver_id)]));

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
          <span
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono ${
              wsConnected
                ? "border-emerald-600/60 bg-emerald-950/60 text-emerald-300"
                : "border-red-600 bg-red-950 text-red-300"
            }`}
          >
            <Activity className="h-3.5 w-3.5" />
            Go Vital: {wsConnected ? "ONLINE" : "OFFLINE"}
          </span>

          <span className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-cyan-300">
            <Cpu className="h-3.5 w-3.5" />
            {perc ? `${perc.latency.fps.toFixed(1)} FPS (${perc.latency.inference_ms.toFixed(1)}ms)` : "Waiting AI"}
          </span>

          {/* Driver Profile Selector */}
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1">
            <UserCheck className={`h-3.5 w-3.5 ${perc?.calibrated ? "text-emerald-400" : "text-slate-400"}`} />
            <select
              aria-label="Driver Profile"
              value={selectedDriver}
              onChange={(e) => {
                handleSelectDriver(e.target.value);
                e.currentTarget.blur();
              }}
              className="bg-transparent font-mono text-xs text-slate-200 focus:outline-none"
            >
              {driverIds.map((id) => {
                const prof = profileMap.get(id);
                return (
                  <option key={id} value={id} className="bg-slate-900 text-slate-200">
                    {id} {prof ? `✓ (${prof.ear_open.toFixed(2)}/${prof.ear_closed.toFixed(2)})` : ""}
                  </option>
                );
              })}
            </select>
          </div>

          <button
            onClick={(e) => {
              sendCmd("START_CALIBRATION", { driver_id: selectedDriver });
              e.currentTarget.blur();
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1 font-semibold transition ${
              calActive
                ? "border-amber-400 bg-amber-950/70 text-amber-200 animate-pulse"
                : "border-cyan-500/60 bg-cyan-950/50 text-cyan-200 hover:bg-cyan-900/60"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {calActive ? `Calibrating ${calPct}%` : "Calibrate (8s)"}
          </button>

          <button
            onClick={(e) => {
              setJruOpen(true);
              e.currentTarget.blur();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 font-semibold text-slate-200 hover:border-amber-400"
          >
            <Database className="h-3.5 w-3.5 text-amber-400" /> JRU ({cab.jru_event_count})
          </button>
        </div>
      </header>

      {/* Main 2-Column Industrial Cab Layout */}
      <main className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Cab Vision, Gaze Radar, Latency Profiling & Sifa Console */}
        <section className="lg:col-span-5 space-y-4">
          <div className="rounded-xl border border-etcs-border bg-etcs-panel p-3 shadow-lg space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Eye className="h-4 w-4 text-cyan-400" /> In-Cab Biometric Sensor
              </span>
              <div className="flex gap-1">
                {(["PRIVACY_WIREFRAME", "CLAHE_SPLIT", "AR_OVERLAY"] as const).map((m) => (
                  <button
                    key={m}
                    onClick={(e) => {
                      cycleViewMode(m);
                      e.currentTarget.blur();
                    }}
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
                  No video stream yet — start Python Worker with{" "}
                  <span className="text-cyan-400">--ws-url ws://127.0.0.1:8080/ws/perception</span>.
                  <br />
                  (Go Vital Engine operates autonomously in Fail-Safe mode!)
                </div>
              )}

              {perc && (
                <div className="absolute top-2 left-2 right-2 flex flex-wrap items-center justify-between gap-1.5 text-[10px] font-mono">
                  <div className="flex flex-wrap gap-1.5">
                    <span className="rounded bg-black/75 px-2 py-0.5 text-cyan-300 border border-slate-700">
                      Eye: {perc.eye_state}
                    </span>
                    <span
                      className={`rounded bg-black/75 px-2 py-0.5 border ${
                        perc.quality.health === "OK"
                          ? "text-emerald-300 border-emerald-700/60"
                          : perc.quality.health === "LOW_LIGHT_CLAHE"
                          ? "text-cyan-300 border-cyan-600/70"
                          : "text-rose-300 border-rose-600/80"
                      }`}
                    >
                      {perc.quality.health}
                    </span>
                    {perc.quality.clahe_active && (
                      <span className="rounded bg-emerald-950/90 px-2 py-0.5 text-emerald-300 border border-emerald-600">
                        NIGHT CLAHE
                      </span>
                    )}
                  </div>
                  {perc.calibrated && !calActive && (
                    <span className="inline-flex items-center gap-1 rounded bg-emerald-950/85 px-2 py-0.5 text-emerald-300 border border-emerald-600/60">
                      <CheckCircle2 className="h-3 w-3" /> {perc.driver_id}
                    </span>
                  )}
                </div>
              )}

              {/* Live 2-Stage Calibration Guided Overlay */}
              {calActive && perc && (
                <div className="absolute inset-x-3 bottom-3 rounded-xl border border-cyan-400/80 bg-slate-950/92 p-3 shadow-2xl backdrop-blur-sm">
                  <div className="flex items-center justify-between text-xs font-mono mb-1">
                    <span className="font-bold text-cyan-300">
                      {calStage === "LOOK_STRAIGHT_OPEN"
                        ? "STAGE 1 / 2 — LOOK STRAIGHT AHEAD"
                        : "STAGE 2 / 2 — CLOSE EYES GENTLY"}
                    </span>
                    <span className="text-amber-300 font-bold">{calPct}%</span>
                  </div>
                  <p className="text-[11px] text-slate-200 mb-2">{perc.calibration_message}</p>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full transition-all duration-100 ${
                        calStage === "LOOK_STRAIGHT_OPEN" ? "bg-cyan-400" : "bg-amber-400"
                      }`}
                      style={{ width: `${calPct}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            {perc && (
              <div className="grid grid-cols-4 gap-2 text-center font-mono text-[11px]">
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">nEAR</div>
                  <div className="text-cyan-300 font-bold">{perc.aperture_fused.toFixed(2)}</div>
                </div>
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">Lum Mean</div>
                  <div className="text-slate-200">{perc.quality.luminance_mean.toFixed(0)}</div>
                </div>
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">Blur Var</div>
                  <div className="text-slate-200">{perc.quality.blur_laplacian_var.toFixed(0)}</div>
                </div>
                <div className="rounded bg-slate-900 p-1.5 border border-slate-800">
                  <div className="text-slate-500 text-[10px]">MAR</div>
                  <div className={perc.yawn_active ? "text-amber-300 font-bold" : "text-slate-200"}>
                    {perc.raw_mar.toFixed(2)}
                  </div>
                </div>
              </div>
            )}

            <GazeZoneRadar perception={perc} />
            <LatencyBreakdownBar latency={perc?.latency} engine={perc?.perception_engine} />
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

        {/* Right: XAI Fatigue, Physics + Auto Journey, Live Charts & Stress Lab */}
        <section className="lg:col-span-7 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <FatigueXaiPanel perception={perc} />
            <BrakingPhysicsHud
              physics={cab.physics}
              onSetSpeed={(speed_kmh) => sendCmd("SET_SPEED", { speed_kmh })}
              onSetProfile={(profile) => sendCmd("SET_TRAIN_PROFILE", { profile })}
              onToggleAutoJourney={(enabled) => sendCmd("SET_AUTO_JOURNEY", { enabled })}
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
