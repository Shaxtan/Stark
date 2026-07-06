import * as React from "react";
import { cn } from "@/lib/utils";
import type { StatusKey } from "@/lib/demo-data";

const STATUS: Record<StatusKey, { label: string; dot: string; text: string; ring: string }> = {
  operational: { label: "Operational", dot: "bg-emerald-400", text: "text-emerald-300", ring: "ring-emerald-400/20 bg-emerald-400/10" },
  busy: { label: "Busy", dot: "bg-blue-400", text: "text-blue-300", ring: "ring-blue-400/20 bg-blue-400/10" },
  paused: { label: "Paused", dot: "bg-amber-400", text: "text-amber-300", ring: "ring-amber-400/20 bg-amber-400/10" },
  error: { label: "Error", dot: "bg-rose-400", text: "text-rose-300", ring: "ring-rose-400/20 bg-rose-400/10" },
  offline: { label: "Offline", dot: "bg-slate-500", text: "text-slate-400", ring: "ring-slate-500/20 bg-slate-500/10" },
};

export interface StatusPillProps {
  status: StatusKey;
  label?: string;
  pulse?: boolean;
  className?: string;
}

/** Colored status pill — Operational / Busy / Paused / Error / Offline. */
export function StatusPill({ status, label, pulse, className }: StatusPillProps) {
  const s = STATUS[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium ring-1 ring-inset",
        s.ring,
        s.text,
        className,
      )}
    >
      <span className="relative flex h-1.5 w-1.5">
        {pulse && (
          <span
            className={cn(
              "absolute inline-flex h-full w-full animate-ping rounded-full opacity-60",
              s.dot,
            )}
          />
        )}
        <span className={cn("relative inline-flex h-1.5 w-1.5 rounded-full", s.dot)} />
      </span>
      {label ?? s.label}
    </span>
  );
}

/** Generic chip for tags / risk levels. */
export function Badge({
  children,
  className,
  tone = "neutral",
}: {
  children: React.ReactNode;
  className?: string;
  tone?: "neutral" | "blue" | "violet" | "emerald" | "amber" | "rose";
}) {
  const tones: Record<string, string> = {
    neutral: "bg-white/5 text-muted-foreground ring-white/10",
    blue: "bg-blue-400/10 text-blue-300 ring-blue-400/20",
    violet: "bg-violet-400/10 text-violet-300 ring-violet-400/20",
    emerald: "bg-emerald-400/10 text-emerald-300 ring-emerald-400/20",
    amber: "bg-amber-400/10 text-amber-300 ring-amber-400/20",
    rose: "bg-rose-400/10 text-rose-300 ring-rose-400/20",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
