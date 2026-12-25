import React from "react";
import { FlaskConical } from "lucide-react";

export interface StressState {
  tunnel_blackout: boolean;
  bridge_strobe: boolean;
  sun_glare: boolean;
  cab_vibration_blur: boolean;
  camera_drop: boolean;
  force_clahe: boolean;
}

interface Props {
  stress: StressState;
  onToggle: (key: keyof StressState) => void;
}

const LABELS: { key: keyof StressState; title: string; desc: string }[] = [
  { key: "tunnel_blackout", title: "Tunnel Blackout", desc: "Low-light + sensor noise" },
  { key: "bridge_strobe", title: "Bridge Strobe (6 Hz)", desc: "Flickering mast shadows" },
  { key: "sun_glare", title: "Sun Glare", desc: "Low-angle windshield reflection" },
  { key: "cab_vibration_blur", title: "Cab Vibration Blur", desc: "High-speed track joint motion" },
  { key: "force_clahe", title: "Force Night CLAHE", desc: "Test histogram enhancement" },
  { key: "camera_drop", title: "Camera Drop (Watchdog)", desc: "Tests Go Fail-Safe fallback" },
];

export const StressLabPanel: React.FC<Props> = ({ stress, onToggle }) => {
  return (
    <div className="rounded-xl border border-etcs-border bg-etcs-panel p-4 shadow-lg">
      <div className="flex items-center gap-2 mb-3">
        <FlaskConical className="h-4 w-4 text-amber-400" />
        <h2 className="text-sm font-semibold tracking-wider text-slate-200 uppercase">
          Cab Lighting & Sensor Stress Lab
        </h2>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
        {LABELS.map((item) => {
          const active = stress[item.key];
          return (
            <button
              key={item.key}
              onClick={(e) => {
                onToggle(item.key);
                e.currentTarget.blur();
              }}
              className={`rounded-lg border px-2.5 py-2 text-left transition ${
                active
                  ? "border-amber-500 bg-amber-950/60 text-amber-200"
                  : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-600"
              }`}
            >
              <div className="text-xs font-semibold">{item.title}</div>
              <div className="text-[10px] text-slate-400">{item.desc}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
