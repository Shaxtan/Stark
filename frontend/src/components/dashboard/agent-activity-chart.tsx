"use client";

import { AlertTriangle, BarChart3 } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { GlowAreaChart } from "@/components/charts/glow-area-chart";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const HEIGHT = 260;

/** Centered notice that occupies the chart area, preserving card height. */
function ChartNotice({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-2 text-center text-xs text-muted-foreground"
      style={{ height: HEIGHT }}
    >
      {children}
    </div>
  );
}

/**
 * Agent Activity — hourly agent-run throughput over the last 24h.
 * Live from GET /dashboard/activity (Phase 2.3). UI/animation preserved.
 */
export function AgentActivityChart({ className }: { className?: string }) {
  const { data, error } = useApiResource(() => api.dashboardActivity());

  return (
    <Card delay={0.05} className={cn(className)}>
      <CardHeader>
        <div>
          <CardTitle>Agent Activity</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Task throughput over the last 24 hours
          </p>
        </div>
        <span className="tabular text-xs text-muted-foreground">
          peak{" "}
          <span className="font-semibold text-foreground">
            {data ? `${data.peak}/h` : "—"}
          </span>
        </span>
      </CardHeader>

      {error ? (
        <ChartNotice>
          <AlertTriangle className="h-5 w-5 text-rose-300" />
          Couldn’t load activity data.
        </ChartNotice>
      ) : !data ? (
        <div
          className="animate-pulse rounded-xl bg-white/[0.04]"
          style={{ height: HEIGHT }}
        />
      ) : data.total === 0 ? (
        <ChartNotice>
          <BarChart3 className="h-5 w-5 opacity-60" />
          No agent activity in the last 24 hours.
        </ChartNotice>
      ) : (
        <GlowAreaChart data={data.series} accent="blue" height={HEIGHT} />
      )}
    </Card>
  );
}
