"use client";

import { motion } from "framer-motion";
import { cn } from "@/lib/utils";

const ACCENT: Record<string, string> = {
  blue: "from-blue-500 to-cyan-400",
  cyan: "from-cyan-400 to-teal-300",
  emerald: "from-emerald-500 to-teal-400",
  violet: "from-violet-500 to-fuchsia-400",
};

/** Thin gradient progress bar with animated fill. */
export function Progress({
  value,
  accent = "blue",
  className,
}: {
  value: number;
  accent?: keyof typeof ACCENT;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]",
        className,
      )}
    >
      <motion.div
        initial={{ width: 0 }}
        animate={{ width: `${Math.min(100, Math.max(0, value))}%` }}
        transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
        className={cn("h-full rounded-full bg-gradient-to-r", ACCENT[accent])}
      />
    </div>
  );
}

/** Compact radial gauge for memory / usage percentages. */
export function RadialGauge({
  value,
  label,
  sublabel,
  accent = "#3B82F6",
  size = 132,
}: {
  value: number;
  label?: string;
  sublabel?: string;
  accent?: string;
  size?: number;
}) {
  const stroke = 10;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const offset = c - (Math.min(100, value) / 100) * c;

  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="rgba(255,255,255,0.07)"
          strokeWidth={stroke}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={accent}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
          style={{ filter: `drop-shadow(0 0 6px ${accent}99)` }}
        />
      </svg>
      <div className="absolute text-center">
        <div className="tabular text-2xl font-bold text-foreground">{value}%</div>
        {label && <div className="text-[11px] text-muted-foreground">{label}</div>}
        {sublabel && <div className="text-[10px] text-muted-foreground/70">{sublabel}</div>}
      </div>
    </div>
  );
}
