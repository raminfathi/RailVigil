import React from "react";
import { Gauge, Play, Route, Square, TrainFront } from "lucide-react";
import { BrakingPhysicsState } from "../types/cab";

interface Props {
  physics: BrakingPhysicsState;
  onSetSpeed: (kmh: number) => void;
  onSetProfile: (profile: string) => void;
  onToggleAutoJourney: (enabled: boolean) => void;
}

export const BrakingPhysicsHud: React.FC<Props> = ({
  physics,
  onSetSpeed,
  onSetProfile,
  onToggleAutoJourney,
}) => {
  const maxByProfile: Record<string, number> = {
    REGIONAL_EMU: 160,
    HIGHSPEED_ICE: 250,
    HEAVY_FREIGHT: 100,
  };
  const maxKmh = maxByProfile[physics.train_profile] ?? 160;
  const legProgressPct = Math.max(0, Math.min(100, ((1.8 - physics.distance_to_next_km) / 1.8) * 100));

  const phaseBadge: Record<string, string> = {
    STATION_DWELL: "border-amber-500/60 bg-amber-950/60 text-amber-300",
    ACCELERATING: "border-cyan-500/60 bg-cyan-950/60 text-cyan-300",
    MAINLINE_CRUISE: "border-emerald-500/60 bg-emerald-950/60 text-emerald-300",
    SPEED_RESTRICTION: "border-orange-500/60 bg-orange-950/60 text-orange-300",
    STATION_APPROACH: "border-sky-500/60 bg-sky-950/60 text-sky-300",
    EMERGENCY_HALT: "border-rose-500 bg-rose-950/80 text-rose-200",
    MANUAL_CONTROL: "border-slate-700 bg-slate-900 text-slate-400",
  };

  return (
    <div className="rounded-xl border border-etcs-border bg-etcs-panel p-4 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wider text-slate-200 uppercase">
          <Gauge className="h-4 w-4 text-cyan-400" />
          Train Braking Physics
        </h2>
        <div className="flex items-center gap-1.5">
          <button
            onClick={(e) => {
              onToggleAutoJourney(!physics.auto_journey_active);
              e.currentTarget.blur();
            }}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-mono font-semibold transition ${
              physics.auto_journey_active
                ? "border-emerald-500 bg-emerald-950/70 text-emerald-200 hover:bg-emerald-900/70"
                : "border-cyan-500/60 bg-cyan-950/40 text-cyan-200 hover:bg-cyan-900/50"
            }`}
            title="Simulates Station Dwell (0 km/h) -> Mainline Cruise -> Speed Restriction -> Next Station Stop"
          >
            {physics.auto_journey_active ? <Square className="h-3 w-3" /> : <Play className="h-3 w-3" />}
            {physics.auto_journey_active ? "Stop Auto Run" : "Auto Cab Run"}
          </button>

          <select
            value={physics.train_profile}
            onChange={(e) => {
              onSetProfile(e.target.value);
              e.currentTarget.blur();
            }}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-mono text-cyan-200"
          >
            <option value="REGIONAL_EMU">Regional EMU (160)</option>
            <option value="HIGHSPEED_ICE">High-Speed ICE (250)</option>
            <option value="HEAVY_FREIGHT">Heavy Freight (100)</option>
          </select>
        </div>
      </div>

      {/* Auto Station-to-Station Corridor Banner */}
      {physics.auto_journey_active && (
        <div className="mb-3 rounded-lg border border-slate-800 bg-[#060911] p-2.5 text-xs">
          <div className="flex items-center justify-between gap-2 mb-1.5">
            <span className="flex items-center gap-1.5 font-mono text-[11px] text-slate-200">
              <TrainFront className="h-3.5 w-3.5 text-cyan-400" />
              {physics.current_station} <span className="text-slate-500">→</span>{" "}
              <span className="text-cyan-300">{physics.next_station}</span>
            </span>
            <span
              className={`rounded border px-1.5 py-0.5 font-mono text-[9px] font-bold ${
                phaseBadge[physics.journey_phase] ?? phaseBadge.MANUAL_CONTROL
              }`}
            >
              {physics.journey_phase}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800 mb-1">
            <div
              className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 transition-all duration-150"
              style={{ width: `${legProgressPct}%` }}
            />
          </div>
          <div className="flex justify-between font-mono text-[10px] text-slate-400">
            <span>Next stop: {physics.distance_to_next_km.toFixed(2)} km</span>
            <span>V_limit: {physics.speed_limit_kmh.toFixed(0)} km/h</span>
          </div>
        </div>
      )}

      <div className="mb-3">
        <div className="flex justify-between text-xs mb-1">
          <span className="text-slate-400">
            Actual Speed: <span className="font-mono text-lg font-bold text-white">{physics.speed_kmh.toFixed(1)}</span> km/h
          </span>
          <span className="text-slate-400 font-mono">
            Target: {physics.target_speed_kmh.toFixed(0)} km/h
          </span>
        </div>
        <input
          type="range"
          min={0}
          max={maxKmh}
          step={5}
          value={Math.round(physics.target_speed_kmh)}
          onChange={(e) => {
            onSetSpeed(Number(e.target.value));
            e.currentTarget.blur();
          }}
          className="w-full accent-cyan-400"
        />
      </div>

      <div className="grid grid-cols-3 gap-2 text-xs">
        <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5">
          <div className="text-slate-400">Blind Travel</div>
          <div className={`font-mono text-sm font-bold ${physics.blind_travel_meters > 0 ? "text-rose-400" : "text-amber-300"}`}>
            {physics.blind_travel_meters > 0
              ? `${physics.blind_travel_meters.toFixed(1)} m`
              : `${physics.projected_15s_blind_m.toFixed(1)} m*`}
          </div>
          <div className="text-[10px] text-slate-500">
            {physics.blind_travel_meters > 0 ? "Live microsleep" : "@1.5s microsleep"}
          </div>
        </div>
        <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5">
          <div className="flex items-center gap-1 text-slate-400">
            <Route className="h-3 w-3" /> Stop Dist
          </div>
          <div className="font-mono text-sm font-bold text-cyan-300">
            {physics.stopping_distance_m.toFixed(0)} m
          </div>
          <div className="text-[10px] text-slate-500">
            a={physics.emergency_decel_mps2} m/s²
          </div>
        </div>
        <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5">
          <div className="text-slate-400">Stop Time</div>
          <div className="font-mono text-sm font-bold text-slate-100">
            {physics.estimated_stop_time_sec.toFixed(1)} s
          </div>
          <div className="text-[10px] text-slate-500">
            Build-up {physics.brake_buildup_sec}s
          </div>
        </div>
      </div>
    </div>
  );
};
