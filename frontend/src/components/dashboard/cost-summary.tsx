"use client";

import { DollarSign, AlertTriangle } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { RadialGauge } from "@/components/ui/progress";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

/** Cost Summary — today's LLM spend against the daily cap, live from
 *  GET /metrics/cost, with the top spending agents. */
export function CostSummary({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.costMetrics());

  const pct = data ? Math.min(100, Math.round(data.percent_of_cap)) : 0;
  const accent = pct >= 90 ? "#FB7185" : pct >= 60 ? "#FBBF24" : "#34D399";

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <DollarSign className="h-4 w-4 text-emerald-300" />
          <CardTitle>Cost Summary</CardTitle>
        </div>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load cost.
        </WidgetNotice>
      ) : !data ? (
        <div className="grid flex-1 place-items-center">
          <div className="h-32 w-32 animate-pulse rounded-full bg-white/[0.04]" />
        </div>
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center gap-3">
          <RadialGauge value={pct} label="of daily cap" accent={accent} size={128} />
          <div className="text-center">
            <div className="tabular text-sm font-semibold text-foreground">
              ${data.today_usd.toFixed(2)}{" "}
              <span className="text-muted-foreground">/ ${data.cap_usd.toFixed(0)}</span>
            </div>
            <div className="text-[11px] text-muted-foreground">spent today</div>
          </div>
          {data.by_agent.length > 0 && (
            <div className="w-full space-y-1">
              {data.by_agent.slice(0, 3).map((a) => (
                <div
                  key={a.agent}
                  className="flex items-center justify-between text-[11px]"
                >
                  <span className="truncate text-foreground/80">{a.agent}</span>
                  <span className="tabular text-muted-foreground">
                    ${a.cost_usd.toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
