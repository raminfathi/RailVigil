import React from "react";
import { Gauge, Route } from "lucide-react";
import { BrakingPhysicsState } from "../types/cab";

interface Props {
  physics: BrakingPhysicsState;
  onSetSpeed: (kmh: number) => void;
  onSetProfile: (profile: string) => void;
}

export const BrakingPhysicsHud: React.FC<Props> = ({
  physics,
  onSetSpeed,
  onSetProfile,
}) => {
  const maxByProfile: Record<string, number> = {
    REGIONAL_EMU: 160,
    HIGHSPEED_ICE: 250,
    HEAVY_FREIGHT: 100,
  };
  const maxKmh = maxByProfile[physics.train_profile] ?? 160;

  return (
    <div className="rounded-xl border border-etcs-border bg-etcs-panel p-4 shadow-lg">
      <div className="flex items-center justify-between mb-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wider text-slate-200 uppercase">
          <Gauge className="h-4 w-4 text-cyan-400" />
          Coupled Train Braking Physics
        </h2>
        <select
          value={physics.train_profile}
          onChange={(e) => onSetProfile(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-mono text-cyan-200"
        >
          <option value="REGIONAL_EMU">Regional EMU (160 km/h)</option>
          <option value="HIGHSPEED_ICE">High-Speed ICE (250 km/h)</option>
          <option value="HEAVY_FREIGHT">Heavy Freight (100 km/h)</option>
        </select>
      </div>

      <div className="mb-3">
        <div className="flex justify-between text-xs mb-1">
          <span className="text-slate-400">
            Actual Speed: <span className="font-mono text-lg font-bold text-white">{physics.speed_kmh.toFixed(1)}</span> km/h
          </span>
          <span className="text-slate-400 font-mono">Target: {physics.target_speed_kmh.toFixed(0)} km/h</span>
        </div>
        <input
          type="range"
          min={0}
          max={maxKmh}
          step={5}
          value={physics.target_speed_kmh}
          onChange={(e) => onSetSpeed(Number(e.target.value))}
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