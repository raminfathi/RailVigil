import React from "react";
import { Crosshair } from "lucide-react";
import { PerceptionInput } from "../types/cab";

interface Props {
  perception?: PerceptionInput;
}

/**
 * Cockpit Gaze Zone Target HUD
 * Maps driver relative head orientation (rel_yaw_deg, rel_pitch_deg) directly onto
 * the clinical railway cab geometry thresholds from biometrics.py:
 *  - WINDSHIELD_TRACK: |yaw| <= 18 deg, -12 <= pitch <= 16 deg
 *  - ETCS_DMI_CONSOLE: |yaw| <= 22 deg, -28 <= pitch < -12 deg
 *  - SIDE_OBSERVATION: 18 < |yaw| <= 38 deg
 *  - DISTRACTION_PROLONGED: outside corridor or sustained off-track
 */
export const GazeZoneRadar: React.FC<Props> = ({ perception }) => {
  const yaw = perception?.head_pose.rel_yaw_deg ?? 0;
  const pitch = perception?.head_pose.rel_pitch_deg ?? 0;
  const roll = perception?.head_pose.rel_roll_deg ?? 0;
  const zone = perception?.gaze_zone ?? "UNKNOWN";
  const nod = perception?.head_nod_detected ?? false;
  const faceOk = perception?.face_detected ?? false;
  const distSec = perception?.distraction_duration_s ?? 0;

  // Map yaw [-45, +45] -> x [12, 208], pitch [+24, -36] -> y [10, 122]
  const W = 220;
  const H = 132;
  const mapX = (yDeg: number) => {
    const clamped = Math.max(-45, Math.min(45, yDeg));
    return 12 + ((clamped + 45) / 90) * (W - 24);
  };
  const mapY = (pDeg: number) => {
    const clamped = Math.max(-36, Math.min(24, pDeg));
    return 10 + ((24 - clamped) / 60) * (H - 20);
  };

  const dotX = mapX(yaw);
  const dotY = mapY(pitch);

  const wsX1 = mapX(-18);
  const wsX2 = mapX(18);
  const wsY1 = mapY(16);
  const wsY2 = mapY(-12);

  const dmiX1 = mapX(-22);
  const dmiX2 = mapX(22);
  const dmiY1 = mapY(-12);
  const dmiY2 = mapY(-28);

  const leftMirX1 = mapX(-38);
  const rightMirX2 = mapX(38);

  const dotColor =
    !faceOk
      ? "#64748B"
      : nod || zone === "DISTRACTION_PROLONGED"
      ? "#F43F5E"
      : zone === "SIDE_OBSERVATION"
      ? "#F59E0B"
      : zone === "ETCS_DMI_CONSOLE"
      ? "#38BDF8"
      : "#10B981";

  const zonePillClass =
    zone === "WINDSHIELD_TRACK"
      ? "border-emerald-600/60 bg-emerald-950/60 text-emerald-300"
      : zone === "ETCS_DMI_CONSOLE"
      ? "border-sky-600/60 bg-sky-950/60 text-sky-300"
      : zone === "SIDE_OBSERVATION"
      ? "border-amber-600/60 bg-amber-950/60 text-amber-300"
      : zone === "DISTRACTION_PROLONGED"
      ? "border-rose-500 bg-rose-950/80 text-rose-200"
      : "border-slate-700 bg-slate-900 text-slate-400";

  return (
    <div className="rounded-lg border border-slate-800 bg-[#060911] p-2.5">
      <div className="flex items-center justify-between mb-1.5">
        <span className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-300">
          <Crosshair className="h-3.5 w-3.5 text-cyan-400" />
          Cockpit Gaze Radar HUD
        </span>
        <span className={`rounded border px-1.5 py-0.5 font-mono text-[9px] font-bold ${zonePillClass}`}>
          {nod ? "HEAD NOD!" : zone}
        </span>
      </div>

      <div className="grid grid-cols-12 gap-2 items-center">
        <svg viewBox={`0 0 ${W} ${H}`} className="col-span-8 w-full h-28 rounded border border-slate-800/80 bg-[#050810]">
          {/* Outer Off-Track Warning Perimeter */}
          <rect
            x={8}
            y={6}
            width={W - 16}
            height={H - 12}
            rx={6}
            fill="none"
            stroke="#334155"
            strokeDasharray="3 3"
            strokeWidth={1}
          />

          {/* Left Mirror Corridor */}
          <rect
            x={leftMirX1}
            y={wsY1}
            width={wsX1 - leftMirX1}
            height={wsY2 - wsY1}
            rx={3}
            fill={zone === "SIDE_OBSERVATION" && yaw < 0 ? "rgba(245,158,11,0.22)" : "rgba(30,41,59,0.35)"}
            stroke={zone === "SIDE_OBSERVATION" && yaw < 0 ? "#F59E0B" : "#334155"}
            strokeWidth={1}
          />
          <text
            x={(leftMirX1 + wsX1) / 2}
            y={(wsY1 + wsY2) / 2 + 2}
            textAnchor="middle"
            fontSize="7"
            fill="#94A3B8"
            fontFamily="monospace"
          >
            L-MIR
          </text>

          {/* Right Mirror Corridor */}
          <rect
            x={wsX2}
            y={wsY1}
            width={rightMirX2 - wsX2}
            height={wsY2 - wsY1}
            rx={3}
            fill={zone === "SIDE_OBSERVATION" && yaw > 0 ? "rgba(245,158,11,0.22)" : "rgba(30,41,59,0.35)"}
            stroke={zone === "SIDE_OBSERVATION" && yaw > 0 ? "#F59E0B" : "#334155"}
            strokeWidth={1}
          />
          <text
            x={(wsX2 + rightMirX2) / 2}
            y={(wsY1 + wsY2) / 2 + 2}
            textAnchor="middle"
            fontSize="7"
            fill="#94A3B8"
            fontFamily="monospace"
          >
            R-MIR
          </text>

          {/* Main Windshield Track Zone */}
          <rect
            x={wsX1}
            y={wsY1}
            width={wsX2 - wsX1}
            height={wsY2 - wsY1}
            rx={4}
            fill={zone === "WINDSHIELD_TRACK" ? "rgba(16,185,129,0.16)" : "rgba(15,23,42,0.55)"}
            stroke={zone === "WINDSHIELD_TRACK" ? "#10B981" : "#38BDF8"}
            strokeOpacity={zone === "WINDSHIELD_TRACK" ? 0.9 : 0.45}
            strokeWidth={1.2}
          />
          <text
            x={(wsX1 + wsX2) / 2}
            y={wsY1 + 11}
            textAnchor="middle"
            fontSize="7.5"
            fill="#CBD5E1"
            fontFamily="monospace"
          >
            WINDSHIELD
          </text>

          {/* ETCS DMI Lower Console Zone */}
          <rect
            x={dmiX1}
            y={dmiY1 + 2}
            width={dmiX2 - dmiX1}
            height={dmiY2 - dmiY1 - 2}
            rx={3}
            fill={zone === "ETCS_DMI_CONSOLE" ? "rgba(56,189,248,0.24)" : "rgba(15,23,42,0.45)"}
            stroke={zone === "ETCS_DMI_CONSOLE" ? "#38BDF8" : "#475569"}
            strokeWidth={1}
          />
          <text
            x={(dmiX1 + dmiX2) / 2}
            y={(dmiY1 + dmiY2) / 2 + 3}
            textAnchor="middle"
            fontSize="7.5"
            fill="#7DD3FC"
            fontFamily="monospace"
          >
            ETCS DMI
          </text>

          {/* Center Crosshair Axes */}
          <line x1={mapX(0)} y1={10} x2={mapX(0)} y2={H - 10} stroke="#1E293B" strokeWidth={0.8} />
          <line x1={12} y1={mapY(0)} x2={W - 12} y2={mapY(0)} stroke="#1E293B" strokeWidth={0.8} />

          {/* Live Laser Gaze Reticle */}
          {faceOk && (
            <g>
              <line x1={mapX(0)} y1={mapY(0)} x2={dotX} y2={dotY} stroke={dotColor} strokeOpacity={0.35} strokeWidth={1} />
              <circle cx={dotX} cy={dotY} r={nod ? 10 : 7} fill={dotColor} fillOpacity={0.22} />
              <circle cx={dotX} cy={dotY} r={3.6} fill={dotColor} stroke="#FFFFFF" strokeWidth={1} />
            </g>
          )}
        </svg>

        <div className="col-span-4 space-y-1 font-mono text-[10px]">
          <div className="flex justify-between rounded bg-slate-900/90 px-1.5 py-1 border border-slate-800">
            <span className="text-slate-500">Pitch</span>
            <span className="text-slate-200">{pitch.toFixed(1)}°</span>
          </div>
          <div className="flex justify-between rounded bg-slate-900/90 px-1.5 py-1 border border-slate-800">
            <span className="text-slate-500">Yaw</span>
            <span className="text-slate-200">{yaw.toFixed(1)}°</span>
          </div>
          <div className="flex justify-between rounded bg-slate-900/90 px-1.5 py-1 border border-slate-800">
            <span className="text-slate-500">Roll</span>
            <span className="text-slate-200">{roll.toFixed(1)}°</span>
          </div>
          <div className="flex justify-between rounded bg-slate-900/90 px-1.5 py-1 border border-slate-800">
            <span className="text-slate-500">Off-Trk</span>
            <span className={distSec > 2.0 ? "text-rose-400 font-bold" : "text-slate-300"}>
              {distSec.toFixed(1)}s
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
