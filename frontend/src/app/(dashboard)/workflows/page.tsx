// Workflows — the recurring, automated pipelines the worker runs (Phase 8, Part 7).
// Live from GET /dashboard/brief active_schedules (the same source of truth the
// worker builds its cron jobs from). Replaces the previous demo layer.
"use client";

import { Workflow, Clock, AlertTriangle, Cpu, Newspaper, BrainCircuit, Crown } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const CATEGORY_ICON: Record<string, typeof Workflow> = {
  system: Cpu,
  news: Newspaper,
  memory: BrainCircuit,
  ceo: Crown,
};

export default function WorkflowsPage() {
  const { data, error } = useApiResource(() => api.dashboardBrief());
  const schedules = data?.active_schedules ?? null;

  return (
    <>
      <PageHeading
        title="Workflows"
        subtitle="Scheduled, automated pipelines the worker runs on a cadence — each one a real CEO/agent orchestration through the Execution Engine."
      />

      {error ? (
        <Card hover={false}>
          <WidgetNotice icon={AlertTriangle} tone="error">
            Couldn’t load workflows.
          </WidgetNotice>
        </Card>
      ) : !schedules ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-36 animate-pulse rounded-[20px] bg-white/[0.04]" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {schedules.map((w, i) => {
            const Icon = CATEGORY_ICON[w.category] ?? Workflow;
            return (
              <Card
                key={w.name}
                delay={0.05 * i}
                glow={w.enabled ? "blue" : "none"}
                hover={false}
              >
                <CardHeader>
                  <div className="flex items-center gap-3">
                    <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-cyan-500/25 to-transparent ring-1 ring-inset ring-white/10">
                      <Icon className="h-5 w-5 text-cyan-300" strokeWidth={1.75} />
                    </div>
                    <CardTitle className="capitalize">{w.name.replace(/-/g, " ")}</CardTitle>
                  </div>
                  <StatusPill
                    status={w.enabled ? "operational" : "offline"}
                    label={w.enabled ? "Enabled" : "Disabled"}
                  />
                </CardHeader>

                <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Clock className="h-3.5 w-3.5" />
                  {w.cadence}
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3">
                  <span className="text-[11px] capitalize text-muted-foreground">{w.category} pipeline</span>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </>
  );
}
