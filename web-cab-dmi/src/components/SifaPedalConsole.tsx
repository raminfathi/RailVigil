import React, { useRef } from "react";
import { AlertTriangle, BellRing, OctagonAlert, ShieldCheck, Volume2, VolumeX } from "lucide-react";
import { SifaStatus } from "../types/cab";

interface Props {
  sifa: SifaStatus;
  speedKmh: number;
  muted: boolean;
  onToggleMute: () => void;
  onPedalDown: () => void;
  onPedalUp: () => void;
  onAcknowledge: () => void;
  onResetBrake: () => void;
  onChangeMode: (mode: string) => void;
}

export const SifaPedalConsole: React.FC<Props> = ({
  sifa,
  speedKmh,
  muted,
  onToggleMute,
  onPedalDown,
  onPedalUp,
  onAcknowledge,
  onResetBrake,
  onChangeMode,
}) => {
  const mouseHoldingRef = useRef(false);

  const badgeColor: Record<string, string> = {
    STANDSTILL_SUPPRESSED: "bg-slate-800 text-slate-300 border-slate-600",
    VIGILANT: "bg-emerald-950/70 text-emerald-300 border-emerald-600/60",
    OPTICAL_PRE_WARNING: "bg-amber-950/80 text-amber-300 border-amber-500 animate-pulse",
    ACOUSTIC_SIFA_ALARM: "bg-red-950/90 text-red-200 border-red-500 animate-pulse",
    PENALTY_EMERGENCY_BRAKE: "bg-red-700 text-white border-red-300",
  };

  return (
    <div className="rounded-xl border border-etcs-border bg-etcs-panel p-4 shadow-lg">
      <div className="flex items-center justify-between mb-3">
        <div>
          <h2 className="text-sm font-semibold tracking-wider text-slate-200 uppercase">
            Digital Sifa (UIC 641)
          </h2>
          <p className="text-xs text-slate-400">
            Adaptive Cycle: <span className="font-mono text-cyan-300">{sifa.adaptive_limit_sec.toFixed(1)}s</span> | Reason:{" "}
            <span className="font-mono text-slate-300">{sifa.trigger_reason}</span>
          </p>
        </div>
        <button
          onClick={(e) => {
            onToggleMute();
            e.currentTarget.blur();
          }}
          className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-300 hover:border-cyan-500"
        >
          {muted ? <VolumeX className="h-3.5 w-3.5 text-rose-400" /> : <Volume2 className="h-3.5 w-3.5 text-emerald-400" />}
          {muted ? "Muted" : "Cab Audio"}
        </button>
      </div>

      <div className={`mb-3 flex items-center justify-between rounded-lg border px-3 py-2.5 ${badgeColor[sifa.state] ?? "bg-slate-800"}`}>
        <div className="flex items-center gap-2 font-mono text-xs font-bold">
          {sifa.emergency_brake ? (
            <OctagonAlert className="h-4 w-4" />
          ) : sifa.acoustic_horn ? (
            <BellRing className="h-4 w-4" />
          ) : sifa.optical_lamp ? (
            <AlertTriangle className="h-4 w-4" />
          ) : (
            <ShieldCheck className="h-4 w-4" />
          )}
          {sifa.state}
        </div>
        <span className="font-mono text-sm font-bold">{sifa.time_remaining_sec.toFixed(1)}s</span>
      </div>

      {/* Countdown Bar */}
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800 mb-3">
        <div
          className={`h-full transition-all duration-75 ${
            sifa.emergency_brake || sifa.acoustic_horn
              ? "bg-red-500"
              : sifa.optical_lamp
              ? "bg-amber-400"
              : "bg-cyan-400"
          }`}
          style={{ width: `${Math.round(sifa.phase_progress_ratio * 100)}%` }}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <select
          value={sifa.mode}
          onChange={(e) => {
            onChangeMode(e.target.value);
            e.currentTarget.blur();
          }}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200"
        >
          <option value="HOLD_AND_RELEASE">UIC 641 Hold & Periodic Release</option>
          <option value="ACKNOWLEDGE_TOGGLE">Tap-to-Acknowledge Mode</option>
        </select>

        {sifa.fail_safe_degraded && (
          <span className="rounded bg-amber-950/80 border border-amber-600/60 px-2 py-1 text-[11px] font-mono text-amber-300">
            FAIL-SAFE WATCHDOG (CLASSIC 30s)
          </span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2">
        {sifa.mode === "HOLD_AND_RELEASE" ? (
          <button
            onMouseDown={(e) => {
              mouseHoldingRef.current = true;
              onPedalDown();
              e.currentTarget.blur();
            }}
            onMouseUp={(e) => {
              mouseHoldingRef.current = false;
              onPedalUp();
              e.currentTarget.blur();
            }}
            onMouseLeave={() => {
              if (mouseHoldingRef.current) {
                mouseHoldingRef.current = false;
                onPedalUp();
              }
            }}
            onTouchStart={onPedalDown}
            onTouchEnd={onPedalUp}
            className={`col-span-2 rounded-lg border py-3 font-mono text-xs font-bold transition ${
              sifa.pedal_pressed
                ? "border-emerald-500 bg-emerald-950/60 text-emerald-200"
                : "border-amber-500 bg-amber-950/60 text-amber-200"
            }`}
          >
            {sifa.pedal_pressed
              ? "PEDAL HELD — Release & Re-press [SPACEBAR] to Reset Cycle"
              : "PEDAL RELEASED — Hold [SPACEBAR] Now!"}
          </button>
        ) : (
          <button
            onClick={(e) => {
              onAcknowledge();
              e.currentTarget.blur();
            }}
            className="col-span-2 rounded-lg border border-cyan-500/70 bg-cyan-950/50 py-3 font-mono text-xs font-bold text-cyan-200 hover:bg-cyan-900/60"
          >
            ACKNOWLEDGE SIFA [SPACEBAR]
          </button>
        )}

        {sifa.emergency_brake && (
          <button
            onClick={(e) => {
              onResetBrake();
              e.currentTarget.blur();
            }}
            disabled={speedKmh > 0.5}
            className={`col-span-2 rounded-lg border py-2.5 font-mono text-xs font-bold ${
              speedKmh <= 0.5
                ? "border-emerald-400 bg-emerald-700 text-white hover:bg-emerald-600"
                : "border-slate-700 bg-slate-900 text-slate-500 cursor-not-allowed"
            }`}
          >
            {speedKmh <= 0.5
              ? "TRAIN AT STANDSTILL — CLICK TO RESET EMERGENCY BRAKE"
              : `EMERGENCY BRAKING (${speedKmh.toFixed(1)} km/h) — WAIT FOR STANDSTILL`}
          </button>
        )}
      </div>
    </div>
  );
};
