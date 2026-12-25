import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, FileJson, ShieldAlert, X } from "lucide-react";
import { ChainVerifyResult, JruEventRecord } from "../types/cab";

interface Props {
  apiBase: string;
  open: boolean;
  onClose: () => void;
}

export const JruBlackBoxModal: React.FC<Props> = ({ apiBase, open, onClose }) => {
  const [events, setEvents] = useState<JruEventRecord[]>([]);
  const [selected, setSelected] = useState<JruEventRecord | null>(null);
  const [verify, setVerify] = useState<ChainVerifyResult | null>(null);

  const loadEvents = async () => {
    try {
      const res = await fetch(`${apiBase}/api/jru/events?limit=50`);
      const data = (await res.json()) as JruEventRecord[];
      setEvents(data || []);
      if (data && data.length > 0 && !selected) {
        setSelected(data[0]);
      }
    } catch {
      // ignore offline fetch
    }
  };

  const runVerify = async () => {
    try {
      const res = await fetch(`${apiBase}/api/jru/verify`);
      const data = (await res.json()) as ChainVerifyResult;
      setVerify(data);
    } catch {
      setVerify(null);
    }
  };

  useEffect(() => {
    if (open) {
      void loadEvents();
      void runVerify();
    }
  }, [open]);

  if (!open) return null;

  const trace = selected?.pre_event_trace ?? [];
  const w = 440;
  const h = 110;
  const polyline = (getter: (idx: number) => number, maxV: number) =>
    trace.length < 2
      ? ""
      : trace
          .map((_, i) => {
            const x = (i / Math.max(1, trace.length - 1)) * w;
            const y = h - Math.max(0, Math.min(1, getter(i) / maxV)) * (h - 10) - 5;
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ");

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="max-h-[90vh] w-full max-w-5xl overflow-hidden rounded-2xl border border-slate-700 bg-etcs-panel shadow-2xl flex flex-col">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-bold text-white">JRU Forensic Black Box & Incident Replay</h2>
            {verify && (
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-mono ${
                  verify.valid
                    ? "bg-emerald-950 text-emerald-300 border border-emerald-600/60"
                    : "bg-red-950 text-red-300 border border-red-500"
                }`}
              >
                {verify.valid ? <CheckCircle2 className="h-3.5 w-3.5" /> : <ShieldAlert className="h-3.5 w-3.5" />}
                {verify.valid
                  ? `SHA-256 Chain Verified (${verify.total_records} rows)`
                  : `TAMPER DETECTED at ID #${verify.first_broken_id}`}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={runVerify}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-cyan-300 hover:border-cyan-500"
            >
              Re-Verify Hash Chain
            </button>
            <a
              href={`${apiBase}/api/jru/export?format=csv`}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 hover:border-cyan-500"
            >
              <Download className="h-3.5 w-3.5" /> CSV
            </a>
            <a
              href={`${apiBase}/api/jru/export?format=json`}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 hover:border-cyan-500"
            >
              <FileJson className="h-3.5 w-3.5" /> JSON
            </a>
            <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:text-white">
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 p-4 overflow-y-auto">
          <div className="space-y-2 max-h-[65vh] overflow-y-auto pr-1">
            {events.length === 0 && (
              <div className="rounded-lg border border-slate-800 p-6 text-center text-sm text-slate-400">
                No JRU alarm/brake events recorded yet.
              </div>
            )}
            {events.map((ev) => (
              <button
                key={ev.id}
                onClick={() => setSelected(ev)}
                className={`w-full rounded-lg border p-3 text-left transition ${
                  selected?.id === ev.id
                    ? "border-cyan-500 bg-cyan-950/30"
                    : "border-slate-800 bg-slate-900/70 hover:border-slate-600"
                }`}
              >
                <div className="flex justify-between text-xs font-mono">
                  <span className="font-bold text-amber-300">
                    #{ev.id} {ev.event_type}
                  </span>
                  <span className="text-slate-400">{new Date(ev.timestamp_ms).toLocaleTimeString()}</span>
                </div>
                <div className="mt-1 text-xs text-slate-300">
                  {ev.train_profile} | {ev.speed_kmh.toFixed(1)} km/h | Fatigue {ev.fatigue_index.toFixed(1)} | Stop{" "}
                  {ev.stopping_dist_m.toFixed(0)}m
                </div>
                <div className="mt-1 truncate font-mono text-[10px] text-slate-500">
                  hash: {ev.record_hash}
                </div>
              </button>
            ))}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#060911] p-4">
            {selected ? (
              <div className="space-y-3">
                <div className="flex justify-between items-center">
                  <span className="font-mono text-xs font-bold text-cyan-300">
                    EVENT #{selected.id} REPLAY ({trace.length} pre-event ticks)
                  </span>
                  <span className="font-mono text-xs text-slate-400">{selected.dominant_factor}</span>
                </div>

                {selected.snapshot_jpeg_b64 ? (
                  <img
                    src={`data:image/jpeg;base64,${selected.snapshot_jpeg_b64}`}
                    alt="JRU Snapshot"
                    className="w-full rounded-lg border border-slate-800 object-cover max-h-48"
                  />
                ) : (
                  <div className="rounded-lg border border-slate-800 p-6 text-center text-xs text-slate-500">
                    No snapshot attached
                  </div>
                )}

                <div>
                  <div className="text-xs text-slate-400 mb-1">10-Second Pre-Event Trace (nEAR cyan / Fatigue rose)</div>
                  <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-28 rounded border border-slate-800 bg-black/50">
                    <polyline fill="none" stroke="#22D3EE" strokeWidth="1.8" points={polyline((i) => trace[i].near, 1)} />
                    <polyline fill="none" stroke="#FB7185" strokeWidth="1.8" points={polyline((i) => trace[i].fatigue_index, 100)} />
                  </svg>
                </div>

                <div className="rounded bg-slate-900/90 p-2 font-mono text-[10px] text-slate-400 space-y-1 break-all">
                  <div>prev_hash: {selected.prev_hash}</div>
                  <div>curr_hash: {selected.record_hash}</div>
                </div>
              </div>
            ) : (
              <div className="text-sm text-slate-500 text-center py-12">Select an event to inspect its forensic trace.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};