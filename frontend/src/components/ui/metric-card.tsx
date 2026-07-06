"use client";

import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { Card } from "./card";
import { resolveIcon } from "./icon";
import { cn } from "@/lib/utils";
import type { MetricStat } from "@/lib/demo-data";

const ACCENT: Record<MetricStat["accent"], { text: string; glow: string; from: string }> = {
  blue: { text: "text-blue-300", glow: "shadow-[0_0_30px_-8px_rgba(59,130,246,0.6)]", from: "from-blue-500/20" },
  cyan: { text: "text-cyan-300", glow: "shadow-[0_0_30px_-8px_rgba(34,211,238,0.6)]", from: "from-cyan-500/20" },
  emerald: { text: "text-emerald-300", glow: "shadow-[0_0_30px_-8px_rgba(52,211,153,0.6)]", from: "from-emerald-500/20" },
  violet: { text: "text-violet-300", glow: "shadow-[0_0_30px_-8px_rgba(139,92,246,0.6)]", from: "from-violet-500/20" },
  teal: { text: "text-teal-300", glow: "shadow-[0_0_30px_-8px_rgba(45,212,191,0.6)]", from: "from-teal-500/20" },
  amber: { text: "text-amber-300", glow: "shadow-[0_0_30px_-8px_rgba(251,191,36,0.6)]", from: "from-amber-500/20" },
};

export function MetricCard({ stat, delay = 0 }: { stat: MetricStat; delay?: number }) {
  const Icon = resolveIcon(stat.icon);
  const a = ACCENT[stat.accent];
  const up = stat.delta >= 0;
  const flat = stat.delta === 0;

  return (
    <Card delay={delay} glow="none" className="p-4">
      <div className="flex items-start justify-between">
        <div
          className={cn(
            "grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br to-transparent ring-1 ring-white/10",
            a.from,
            a.glow,
          )}
        >
          <Icon className={cn("h-5 w-5", a.text)} strokeWidth={1.75} />
        </div>
        {!flat && (
          <span
            className={cn(
              "inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[11px] font-medium",
              up ? "text-emerald-300" : "text-rose-300",
            )}
          >
            {up ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
            {Math.abs(stat.delta)}%
          </span>
        )}
      </div>
      <div className="mt-4">
        <div className="tabular text-2xl font-bold tracking-tight text-foreground">
          {stat.value}
        </div>
        <div className="mt-0.5 text-xs text-muted-foreground">{stat.label}</div>
      </div>
    </Card>
  );
}
