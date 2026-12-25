import React from "react";
import { PerceptionInput } from "../types/cab";

interface Props {
  perception?: PerceptionInput;
}

export const FatigueXaiPanel: React.FC<Props> = ({ perception }) => {
  const score = perception?.fatigue_index ?? 0;
  const level = perception?.fatigue_level ?? "NO_SENSOR";
  const xai = perception?.xai;

  const strokeColor =
    score >= 75 ? "#EF4444" : score >= 50 ? "#F97316" : score >= 25 ? "#F59E0B" : "#10B981";
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - Math.min(100, Math.max(0, score)) / 100);

  const factors = [
    { label: "PERCLOS P80", val: xai?.perclos_pts ?? 0, max: 40, color: "bg-cyan-400" },
    { label: "Microsleep", val: xai?.microsleep_pts ?? 0, max: 45, color: "bg-rose-500" },
    { label: "Head-Nod Drop", val: xai?.head_nod_pts ?? 0, max: 22, color: "bg-orange-400" },
    { label: "Heavy Blinks", val: xai?.heavy_blink_pts ?? 0, max: 18, color: "bg-amber-400" },
    { label: "Yawn Cluster", val: xai?.yawn_pts ?? 0, max: 16, color: "bg-yellow-400" },
    { label: "Gaze Distraction", val: xai?.gaze_distraction_pts ?? 0, max: 15, color: "bg-purple-400" },
  ];

  return (
    <div className="rounded-xl border border-etcs-border bg-etcs-panel p-4 shadow-lg">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-sm font-semibold tracking-wider text-slate-200 uppercase">
          Explainable Fatigue Index (XAI)
        </h2>
        <span className="font-mono text-xs text-slate-400">
          Dominant: <span className="text-cyan-300">{xai?.dominant_factor ?? "NONE"}</span>
        </span>
      </div>

      <div className="flex items-center gap-5 mb-4">
        <div className="relative flex items-center justify-center shrink-0">
          <svg className="h-32 w-32 -rotate-90">
            <circle cx="64" cy="64" r={radius} stroke="#1E293B" strokeWidth="10" fill="none" />
            <circle
              cx="64"
              cy="64"
              r={radius}
              stroke={strokeColor}
              strokeWidth="10"
              strokeLinecap="round"
              fill="none"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              className="transition-all duration-200"
            />
          </svg>
          <div className="absolute text-center">
            <div className="font-mono text-2xl font-bold text-white">{score.toFixed(0)}</div>
            <div className="text-[10px] font-mono text-slate-400">/ 100</div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 w-full text-xs">
          <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2">
            <div className="text-slate-400">PERCLOS P80</div>
            <div className="font-mono text-sm font-bold text-cyan-300">
              {(perception?.perclos_p80 ?? 0).toFixed(1)}%
            </div>
          </div>
          <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2">
            <div className="text-slate-400">Blink Rate</div>
            <div className="font-mono text-sm font-bold text-slate-100">
              {(perception?.blink_rate_bpm ?? 0).toFixed(0)} bpm
            </div>
          </div>
          <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2">
            <div className="text-slate-400">Heavy Blinks</div>
            <div className="font-mono text-sm font-bold text-amber-300">
              {perception?.heavy_blink_count_60s ?? 0} / 60s
            </div>
          </div>
          <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2 min-w-0">
            <div className="text-slate-400">Status</div>
            <div
              className="font-mono text-[10px] font-bold truncate"
              style={{ color: strokeColor }}
              title={level}
            >
              {level}
            </div>
          </div>
        </div>
      </div>

      {/* XAI Additive Factor Attribution */}
      <div className="space-y-1.5">
        {factors.map((f) => (
          <div key={f.label} className="flex items-center gap-2 text-xs">
            <span className="w-28 text-slate-400 truncate">{f.label}</span>
            <div className="h-2 flex-1 rounded-full bg-slate-800 overflow-hidden">
              <div
                className={`h-full ${f.color} transition-all duration-150`}
                style={{ width: `${Math.min(100, (f.val / f.max) * 100)}%` }}
              />
            </div>
            <span className="w-10 text-right font-mono text-slate-300">+{f.val.toFixed(0)}</span>
          </div>
        ))}
      </div>
    </div>
  );
};