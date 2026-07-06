// Metrics — cost vs. budget, throughput, latency; kill switch (MVP §14).
// Live data from api.costMetrics() / api.throughputMetrics().
"use client";

import { Power, Play, ShieldAlert, AlertTriangle } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/ui/metric-card";
import { GlowAreaChart } from "@/components/charts/glow-area-chart";
import { RadialGauge } from "@/components/ui/progress";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import type { MetricStat } from "@/lib/demo-data";

function fmtMs(ms: number | null): string {
  if (ms == null) return "—";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`;
}

export default function MetricsPage() {
  const { data: cost } = useApiResource(() => api.costMetrics());
  const { data: tput, error: tputErr } = useApiResource(() => api.throughputMetrics());

  // Build metric cards from real aggregates (delta omitted — no prior period yet).
  const cards: MetricStat[] = [
    { key: "cost", label: "Cost (today)", value: `$${(cost?.today_usd ?? 0).toFixed(2)}`, delta: 0, icon: "DollarSign", accent: "emerald" },
    { key: "runs", label: "Runs (24h)", value: String(tput?.total_runs ?? 0), delta: 0, icon: "Activity", accent: "cyan" },
    { key: "success", label: "Success Rate", value: `${Math.round((tput?.success_rate ?? 0) * 100)}%`, delta: 0, icon: "BrainCircuit", accent: "blue" },
    { key: "queue", label: "Queue Depth", value: String(tput?.queue_depth ?? 0), delta: 0, icon: "ListTodo", accent: "violet" },
    { key: "p95", label: "Latency p95", value: fmtMs(tput?.latency_p95_ms ?? null), delta: 0, icon: "Activity", accent: "amber" },
    { key: "errors", label: "Errors (24h)", value: String(tput?.error ?? 0), delta: 0, icon: "BookOpen", accent: "teal" },
  ];

  const cap = cost?.cap_usd ?? 10;

  return (
    <>
      <PageHeading
        title="Metrics"
        subtitle="Cost against budget, throughput, and latency — with the global kill switch."
      />

      {/* Kill switch (control surface — wiring tracked separately, H-21) */}
      <Card delay={0} hover={false} className="border-rose-400/15">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-rose-500/25 to-transparent ring-1 ring-inset ring-rose-400/20">
              <ShieldAlert className="h-5 w-5 text-rose-300" strokeWidth={1.75} />
            </div>
            <div>
              <CardTitle>Global Kill Switch</CardTitle>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Immediately halt all agents and workers (H-21).
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="md">
              <Play className="h-4 w-4" />
              Resume
            </Button>
            <Button variant="danger" size="md">
              <Power className="h-4 w-4" />
              Halt all
            </Button>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {cards.map((m, i) => (
          <MetricCard key={m.key} stat={m} delay={0.05 * i} />
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card delay={0.05} className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>Cost vs. Budget</CardTitle>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Daily spend · cap ${cap.toFixed(2)}/day (H-22)
              </p>
            </div>
            <span className="tabular text-xs text-muted-foreground">
              today{" "}
              <span className="font-semibold text-emerald-300">
                ${(cost?.today_usd ?? 0).toFixed(2)}
              </span>
            </span>
          </CardHeader>
          <GlowAreaChart data={cost?.series ?? []} accent="emerald" height={260} prefix="$" />
        </Card>

        <Card delay={0.1} className="grid place-items-center">
          <div className="py-4 text-center">
            <RadialGauge
              value={Math.round(cost?.percent_of_cap ?? 0)}
              label="of daily cap"
              accent="#34D399"
            />
            <p className="mt-3 text-xs text-muted-foreground">Budget consumed</p>
          </div>
        </Card>
      </div>

      <Card delay={0.15}>
        <CardHeader>
          <div>
            <CardTitle>Throughput</CardTitle>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Agent runs per hour · last 24h
            </p>
          </div>
        </CardHeader>
        {tputErr ? (
          <WidgetNotice icon={AlertTriangle} tone="error">
            Couldn’t load throughput metrics.
          </WidgetNotice>
        ) : (
          <GlowAreaChart data={tput?.series ?? []} accent="cyan" height={220} />
        )}
      </Card>
    </>
  );
}
