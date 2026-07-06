"use client";

import { AlertTriangle } from "lucide-react";
import { MetricCard } from "@/components/ui/metric-card";
import { Card } from "@/components/ui/card";
import { api, type MetricStat as ApiMetric } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import type { MetricStat } from "@/lib/demo-data";

// Presentation map: backend supplies semantics (label/value/delta); the icon
// and accent stay a frontend concern so the design system owns the look.
const PRESENTATION: Record<string, { icon: string; accent: MetricStat["accent"] }> = {
  agents: { icon: "Bot", accent: "blue" },
  tasks: { icon: "ListTodo", accent: "cyan" },
  knowledge: { icon: "BookOpen", accent: "violet" },
  cost: { icon: "DollarSign", accent: "emerald" },
  memory: { icon: "BrainCircuit", accent: "teal" },
  api: { icon: "Activity", accent: "amber" },
};

const GRID = "grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6";

function formatValue(m: ApiMetric): string {
  if (m.unit === "usd") return `$${m.value.toFixed(2)}`;
  if (m.unit === "percent") return `${Math.round(m.value)}%`;
  return Math.round(m.value).toLocaleString();
}

function toCardStat(m: ApiMetric): MetricStat {
  const p = PRESENTATION[m.key] ?? { icon: "Activity", accent: "blue" };
  return {
    key: m.key,
    label: m.label,
    value: formatValue(m),
    delta: m.delta,
    icon: p.icon,
    accent: p.accent,
  };
}

function SkeletonCard() {
  return (
    <Card hover={false} className="p-4">
      <div className="flex items-start justify-between">
        <div className="h-10 w-10 animate-pulse rounded-xl bg-white/[0.06]" />
      </div>
      <div className="mt-4 space-y-2">
        <div className="h-6 w-16 animate-pulse rounded bg-white/[0.06]" />
        <div className="h-3 w-20 animate-pulse rounded bg-white/[0.04]" />
      </div>
    </Card>
  );
}

/** Top dashboard summary cards — live from GET /dashboard/summary (Phase 2.1). */
export function SummaryMetrics() {
  const { data, error } = useApiResource(() => api.dashboardSummary());
  const metrics: ApiMetric[] | null = data?.metrics ?? null;

  if (error) {
    return (
      <Card hover={false} className="flex items-center gap-3 border-rose-400/15">
        <AlertTriangle className="h-5 w-5 text-rose-300" />
        <span className="text-sm text-muted-foreground">
          Couldn’t load summary metrics. Check the API connection.
        </span>
      </Card>
    );
  }

  if (!metrics) {
    return (
      <div className={GRID}>
        {Array.from({ length: 6 }).map((_, i) => (
          <SkeletonCard key={i} />
        ))}
      </div>
    );
  }

  return (
    <div className={GRID}>
      {metrics.map((m, i) => (
        <MetricCard key={m.key} stat={toCardStat(m)} delay={0.05 * i} />
      ))}
    </div>
  );
}
