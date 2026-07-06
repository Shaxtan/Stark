"use client";

import { motion } from "framer-motion";
import {
  BrainCircuit,
  Network,
  Cpu,
  ShieldCheck,
  AlertTriangle,
  Gauge,
} from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type IntelStat } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const GROUPS: { id: string; label: string; icon: typeof BrainCircuit; accent: string }[] = [
  { id: "memory", label: "Memory & Knowledge", icon: BrainCircuit, accent: "text-violet-300" },
  { id: "orchestration", label: "Orchestration", icon: Network, accent: "text-blue-300" },
  { id: "execution", label: "Execution", icon: Cpu, accent: "text-cyan-300" },
  { id: "actions", label: "Actions & Governance", icon: ShieldCheck, accent: "text-amber-300" },
];

function fmt(s: IntelStat): string {
  if (s.unit === "percent") return `${s.value}%`;
  if (s.unit === "usd") return `$${s.value.toFixed(2)}`;
  return s.value >= 1000 ? s.value.toLocaleString() : `${s.value}`;
}

export function IntelligenceDashboard() {
  const { data, error } = useApiResource(() => api.intelligenceMetrics());

  if (error)
    return (
      <Card hover={false}>
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load intelligence metrics.
        </WidgetNotice>
      </Card>
    );

  if (!data)
    return (
      <div className="space-y-4">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="h-32 animate-pulse rounded-[20px] bg-white/[0.04]" />
        ))}
      </div>
    );

  const byGroup = (g: string) => data.stats.filter((s) => s.group === g);
  const maxRuns = Math.max(1, ...data.agent_performance.map((a) => a.runs));

  return (
    <div className="space-y-6">
      {GROUPS.map((group, gi) => {
        const stats = byGroup(group.id);
        if (!stats.length) return null;
        return (
          <section key={group.id}>
            <div className="mb-3 flex items-center gap-2">
              <group.icon className={`h-4 w-4 ${group.accent}`} />
              <h2 className="text-sm font-semibold tracking-tight text-foreground/90">
                {group.label}
              </h2>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {stats.map((s, i) => (
                <motion.div
                  key={s.key}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: gi * 0.05 + i * 0.03, duration: 0.4 }}
                >
                  <Card hover={false} className="p-4">
                    <div className="tabular text-2xl font-bold tracking-tight text-foreground">
                      {fmt(s)}
                    </div>
                    <div className="mt-1 text-xs text-muted-foreground">{s.label}</div>
                  </Card>
                </motion.div>
              ))}
            </div>
          </section>
        );
      })}

      {/* Agent performance */}
      <Card hover={false}>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Gauge className="h-4 w-4 text-emerald-300" />
            <CardTitle>Agent performance</CardTitle>
          </div>
        </CardHeader>
        {data.agent_performance.length === 0 ? (
          <WidgetNotice icon={Gauge}>No agent runs recorded yet.</WidgetNotice>
        ) : (
          <div className="space-y-3">
            {data.agent_performance.map((a, i) => (
              <motion.div
                key={a.agent}
                initial={{ opacity: 0, x: -6 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.05, duration: 0.35 }}
                className="flex items-center gap-4"
              >
                <div className="w-24 shrink-0 truncate text-sm font-medium capitalize text-foreground">
                  {a.agent}
                </div>
                <div className="flex-1">
                  <Progress
                    value={(a.runs / maxRuns) * 100}
                    accent={a.success_rate >= 90 ? "emerald" : a.success_rate >= 70 ? "blue" : "violet"}
                  />
                </div>
                <div className="tabular flex shrink-0 items-center gap-4 text-[11px] text-muted-foreground">
                  <span className="w-16 text-right">{a.runs} runs</span>
                  <span className="w-24 text-right">
                    <span
                      className={
                        a.success_rate >= 90
                          ? "text-emerald-300"
                          : a.success_rate >= 70
                            ? "text-blue-300"
                            : "text-amber-300"
                      }
                    >
                      {a.success_rate}%
                    </span>{" "}
                    success
                  </span>
                  <span className="w-16 text-right">${a.cost_usd.toFixed(2)}</span>
                </div>
              </motion.div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
