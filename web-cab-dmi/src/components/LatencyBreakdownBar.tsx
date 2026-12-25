import React from "react";
import { Cpu } from "lucide-react";
import { PipelineLatency } from "../types/cab";

interface Props {
  latency?: PipelineLatency;
  engine?: string;
}

export const LatencyBreakdownBar: React.FC<Props> = ({ latency, engine }) => {
  const cap = latency?.capture_ms ?? 0;
  const prep = latency?.preprocess_ms ?? 0;
  const inf = latency?.inference_ms ?? 0;
  const ana = latency?.analytics_ms ?? 0;
  const sum = Math.max(0.1, cap + prep + inf + ana);
  const total = latency?.total_ms ?? 0;

  const pct = (v: number) => `${Math.max(2, (v / sum) * 100).toFixed(1)}%`;

  return (
    <div className="rounded-lg border border-slate-800 bg-[#060911] p-2.5">
      <div className="flex items-center justify-between text-[10px] mb-1.5">
        <span className="flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-300">
          <Cpu className="h-3.5 w-3.5 text-cyan-400" />
          CPU Pipeline Latency Breakdown
        </span>
        <span className="font-mono text-cyan-300">
          {engine ?? "offline"} · {total.toFixed(1)}ms ({(latency?.fps ?? 0).toFixed(1)} FPS)
        </span>
      </div>

      {/* Proportional 4-stage bar */}
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-900 mb-2">
        <div style={{ width: pct(cap) }} className="bg-slate-400" title={`Capture: ${cap.toFixed(2)}ms`} />
        <div style={{ width: pct(prep) }} className="bg-emerald-400" title={`Preprocess/CLAHE: ${prep.toFixed(2)}ms`} />
        <div style={{ width: pct(inf) }} className="bg-cyan-400" title={`Inference: ${inf.toFixed(2)}ms`} />
        <div style={{ width: pct(ana) }} className="bg-amber-400" title={`Analytics/XAI: ${ana.toFixed(2)}ms`} />
      </div>

      <div className="grid grid-cols-4 gap-1.5 font-mono text-[10px] text-center">
        <div className="rounded bg-slate-900/90 border border-slate-800 px-1 py-1">
          <div className="text-slate-400 text-[9px]">● Capture</div>
          <div className="text-slate-200 font-bold">{cap.toFixed(1)}ms</div>
        </div>
        <div className="rounded bg-slate-900/90 border border-slate-800 px-1 py-1">
          <div className="text-emerald-400 text-[9px]">● CLAHE/QG</div>
          <div className="text-emerald-200 font-bold">{prep.toFixed(1)}ms</div>
        </div>
        <div className="rounded bg-slate-900/90 border border-slate-800 px-1 py-1">
          <div className="text-cyan-400 text-[9px]">● Inference</div>
          <div className="text-cyan-200 font-bold">{inf.toFixed(1)}ms</div>
        </div>
        <div className="rounded bg-slate-900/90 border border-slate-800 px-1 py-1">
          <div className="text-amber-400 text-[9px]">● Bio/XAI</div>
          <div className="text-amber-200 font-bold">{ana.toFixed(1)}ms</div>
        </div>
      </div>
    </div>
  );
};
