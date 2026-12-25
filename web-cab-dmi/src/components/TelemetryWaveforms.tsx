import React from "react";
import { TraceSample } from "../types/cab";

interface Props {
  history: TraceSample[];
}

export const TelemetryWaveforms: React.FC<Props> = ({ history }) => {
  const w = 480;
  const h = 110;

  const toPolyline = (getter: (s: TraceSample) => number, maxVal: number) => {
    if (history.length < 2) return "";
    return history
      .map((s, idx) => {
        const x = (idx / Math.max(1, history.length - 1)) * w;
        const norm = Math.max(0, Math.min(1, getter(s) / maxVal));
        const y = h - norm * (h - 10) - 5;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  };

  return (
    <div className="rounded-xl border border-etcs-border bg-etcs-panel p-4 shadow-lg">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-sm font-semibold tracking-wider text-slate-200 uppercase">
          Live Biometric Waveforms
        </h2>
        <div className="flex items-center gap-3 text-[11px] font-mono">
          <span className="text-cyan-400">● nEAR Aperture</span>
          <span className="text-amber-400">● PERCLOS %</span>
          <span className="text-rose-400">● Fatigue</span>
        </div>
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-28 rounded-lg bg-[#060911] border border-slate-800/80">
        <line x1="0" y1={h * 0.25} x2={w} y2={h * 0.25} stroke="#1E293B" strokeDasharray="3 3" />
        <line x1="0" y1={h * 0.5} x2={w} y2={h * 0.5} stroke="#1E293B" strokeDasharray="3 3" />
        <line x1="0" y1={h * 0.75} x2={w} y2={h * 0.75} stroke="#1E293B" strokeDasharray="3 3" />

        <polyline fill="none" stroke="#22D3EE" strokeWidth="1.8" points={toPolyline((s) => s.near, 1.0)} />
        <polyline fill="none" stroke="#FBBF24" strokeWidth="1.6" points={toPolyline((s) => s.perclos_p80, 100.0)} />
        <polyline fill="none" stroke="#FB7185" strokeWidth="1.8" points={toPolyline((s) => s.fatigue_index, 100.0)} />
      </svg>
    </div>
  );
};