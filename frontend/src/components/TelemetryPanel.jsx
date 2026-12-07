import React, { useEffect, useRef, useState } from "react";

function getCardinal(deg) {
  const dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  return dirs[Math.round(((deg % 360) / 45)) % 8];
}

function generateMockScan(tick) {
  const points = [];
  for (let angle = 0; angle < 360; angle += 4) {
    let dist = 2.2 + Math.sin((angle * Math.PI) / 90) * 0.4 + (Math.random() - 0.5) * 0.08;
    const obstacleAngle = (330 + (tick * 2) % 60) % 360;
    const diff = Math.min(Math.abs(angle - obstacleAngle), 360 - Math.abs(angle - obstacleAngle));
    if (diff < 12) {
      dist = 0.35 + Math.abs(Math.sin(tick * 0.05)) * 0.55;
    }
    points.push({ angle, distance: Math.max(0.15, Math.min(3.0, dist)) });
  }
  return points;
}

export default function TelemetryPanel({
  liveLidarPoints = null,
  liveHeading = null,
  targetHeading = 45,
}) {
  const canvasRef = useRef(null);
  const [isOpen, setIsOpen] = useState(false); // Starts collapsed on mobile
  const [simRunning, setSimRunning] = useState(true);
  const [mockPoints, setMockPoints] = useState(() => generateMockScan(0));
  const [mockHeading, setMockHeading] = useState(42);
  const tickRef = useRef(0);

  const isLive = Array.isArray(liveLidarPoints) && liveLidarPoints.length > 0;
  const scanPoints = isLive ? liveLidarPoints : mockPoints;
  const heading = liveHeading !== null ? liveHeading : mockHeading;

  const minDistance = scanPoints.reduce(
    (min, p) => (p.distance < min ? p.distance : min),
    Infinity
  );

  const robotStatus =
    minDistance < 0.45
      ? { label: "OBSTACLE STOP", dot: "bg-red-500", color: "bg-red-500/20 text-red-400 border-red-500/40" }
      : minDistance < 0.9
      ? { label: "CAUTION", dot: "bg-amber-400", color: "bg-amber-500/20 text-amber-300 border-amber-500/40" }
      : { label: "NAVIGATING", dot: "bg-emerald-400", color: "bg-emerald-500/20 text-emerald-400 border-emerald-500/40" };

  const rawDrift = ((heading - targetHeading + 540) % 360) - 180;
  const drift = Math.round(rawDrift);

  useEffect(() => {
    if (isLive || !simRunning) return;
    const interval = setInterval(() => {
      tickRef.current += 1;
      setMockPoints(generateMockScan(tickRef.current));
      setMockHeading(() => {
        const wobble = Math.sin(tickRef.current * 0.12) * 3.5;
        return Math.round((targetHeading + wobble + 360) % 360);
      });
    }, 120);
    return () => clearInterval(interval);
  }, [isLive, simRunning, targetHeading]);

  useEffect(() => {
    if (!isOpen) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const size = canvas.width;
    const center = size / 2;
    const maxRangeMeters = 3.0;
    const maxRadiusPx = center - 14;

    ctx.clearRect(0, 0, size, size);

    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.arc(center, center, maxRadiusPx, 0, Math.PI * 2);
    ctx.fill();

    [1, 2, 3].forEach((m) => {
      const r = (m / maxRangeMeters) * maxRadiusPx;
      ctx.strokeStyle = "rgba(148, 163, 184, 0.2)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(center, center, r, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = "rgba(148, 163, 184, 0.6)";
      ctx.font = "10px monospace";
      ctx.fillText(`${m}m`, center + 4, center - r + 10);
    });

    ctx.strokeStyle = "rgba(148, 163, 184, 0.15)";
    ctx.beginPath();
    ctx.moveTo(center, center - maxRadiusPx);
    ctx.lineTo(center, center + maxRadiusPx);
    ctx.moveTo(center - maxRadiusPx, center);
    ctx.lineTo(center + maxRadiusPx, center);
    ctx.stroke();

    const stopRadius = (0.45 / maxRangeMeters) * maxRadiusPx;
    ctx.strokeStyle = "rgba(239, 68, 68, 0.45)";
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.arc(center, center, stopRadius, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);

    scanPoints.forEach(({ angle, distance }) => {
      const clamped = Math.min(distance, maxRangeMeters);
      const r = (clamped / maxRangeMeters) * maxRadiusPx;
      const rad = ((angle - 90) * Math.PI) / 180;
      const x = center + r * Math.cos(rad);
      const y = center + r * Math.sin(rad);

      if (distance < 0.45) ctx.fillStyle = "#f87171";
      else if (distance < 0.9) ctx.fillStyle = "#fbbf24";
      else ctx.fillStyle = "#34d399";

      ctx.beginPath();
      ctx.arc(x, y, 2.5, 0, Math.PI * 2);
      ctx.fill();
    });

    ctx.fillStyle = "#38bdf8";
    ctx.beginPath();
    ctx.arc(center, center, 5, 0, Math.PI * 2);
    ctx.fill();
  }, [scanPoints, isOpen]);

  // Collapsed Pill View
  if (!isOpen) {
    return (
      <button
        onClick={() => setIsOpen(true)}
        className="flex items-center gap-2.5 px-3.5 py-2.5 rounded-full bg-slate-900/95 hover:bg-slate-800 text-slate-100 border border-slate-700 shadow-xl backdrop-blur-md transition active:scale-95"
      >
        <span className={`w-2.5 h-2.5 rounded-full animate-pulse ${robotStatus.dot}`} />
        <span className="text-xs font-semibold tracking-wide uppercase">Telemetry</span>
        <span className="text-xs font-mono text-slate-400 border-l border-slate-700 pl-2">
          {minDistance === Infinity ? "--" : `${minDistance.toFixed(1)}m`}
        </span>
      </button>
    );
  }

  // Expanded Panel View
  return (
    <div className="w-[calc(100vw-2rem)] max-w-sm rounded-2xl bg-slate-900/95 border border-slate-700 p-4 text-slate-100 shadow-2xl backdrop-blur-md space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold tracking-wide text-slate-200 uppercase">
            Sensor Telemetry
          </h2>
          <p className="text-xs text-slate-400">
            {isLive ? "Live Pi Stream" : "Simulated Feed"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`px-2 py-0.5 text-[10px] font-mono font-semibold rounded-full border ${robotStatus.color}`}>
            {robotStatus.label}
          </span>
          <button
            onClick={() => setIsOpen(false)}
            aria-label="Collapse Telemetry"
            className="w-7 h-7 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 flex items-center justify-center text-sm font-bold transition"
          >
            ✕
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 items-center">
        <div className="flex flex-col items-center">
          <canvas
            ref={canvasRef}
            width={180}
            height={180}
            className="w-full max-w-[160px] aspect-square rounded-full"
          />
          <div className="mt-1.5 text-[11px] font-mono text-slate-400">
            Min:{" "}
            <span className="text-slate-100 font-semibold">
              {minDistance === Infinity ? "--" : `${minDistance.toFixed(2)}m`}
            </span>
          </div>
        </div>

        <div className="flex flex-col items-center justify-center space-y-2.5">
          <div className="relative w-28 h-28 rounded-full border-2 border-slate-700 bg-slate-950 flex items-center justify-center">
            <span className="absolute top-1 text-[9px] font-mono text-slate-400">N</span>
            <span className="absolute right-1.5 text-[9px] font-mono text-slate-400">E</span>
            <span className="absolute bottom-1 text-[9px] font-mono text-slate-400">S</span>
            <span className="absolute left-1.5 text-[9px] font-mono text-slate-400">W</span>

            <div
              className="absolute inset-0 transition-transform duration-200"
              style={{ transform: `rotate(${targetHeading}deg)` }}
            >
              <div className="mx-auto mt-1 w-1.5 h-2.5 rounded-full bg-emerald-400/80" />
            </div>

            <div
              className="absolute inset-0 flex items-start justify-center transition-transform duration-150"
              style={{ transform: `rotate(${heading}deg)` }}
            >
              <div className="mt-2.5 w-0 h-0 border-l-[5px] border-l-transparent border-r-[5px] border-r-transparent border-b-[14px] border-b-sky-400" />
            </div>

            <div className="text-center z-10">
              <div className="text-lg font-mono font-bold text-slate-100">
                {Math.round(heading)}°
              </div>
              <div className="text-[10px] font-mono text-sky-400">
                {getCardinal(heading)}
              </div>
            </div>
          </div>

          <div className="w-full grid grid-cols-2 gap-1.5 text-center font-mono text-[11px]">
            <div className="rounded-lg bg-slate-800/70 p-1.5">
              <div className="text-slate-400 text-[9px]">TARGET</div>
              <div className="text-emerald-400 font-semibold">{targetHeading}°</div>
            </div>
            <div className="rounded-lg bg-slate-800/70 p-1.5">
              <div className="text-slate-400 text-[9px]">DRIFT</div>
              <div className={Math.abs(drift) > 5 ? "text-amber-300 font-semibold" : "text-slate-200 font-semibold"}>
                {drift > 0 ? `+${drift}°` : `${drift}°`}
              </div>
            </div>
          </div>
        </div>
      </div>

      {!isLive && (
        <div className="pt-2 border-t border-slate-800 flex justify-end">
          <button
            onClick={() => setSimRunning((prev) => !prev)}
            className="px-3 py-1.5 text-xs font-medium rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition"
          >
            {simRunning ? "Pause Simulation" : "Resume Simulation"}
          </button>
        </div>
      )}
    </div>
  );
}