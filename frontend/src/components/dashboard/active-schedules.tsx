"use client";

import { motion } from "framer-motion";
import { CalendarClock, AlertTriangle } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const CATEGORY: Record<string, string> = {
  system: "text-slate-300 bg-slate-400/10",
  news: "text-cyan-300 bg-cyan-400/10",
  memory: "text-violet-300 bg-violet-400/10",
  ceo: "text-amber-300 bg-amber-400/10",
};

/** Active Schedules — the recurring jobs the worker runs, live from
 *  GET /dashboard/brief (single source of truth shared with the worker). */
export function ActiveSchedules({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.dashboardBrief());
  const schedules = data?.active_schedules ?? null;

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <CalendarClock className="h-4 w-4 text-amber-300" />
          <CardTitle>Active Schedules</CardTitle>
        </div>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load schedules.
        </WidgetNotice>
      ) : !schedules ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-9 animate-pulse rounded-lg bg-white/[0.04]" />
          ))}
        </div>
      ) : (
        <div className="space-y-1">
          {schedules.map((s, i) => (
            <motion.div
              key={s.name}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: delay + 0.04 * i, duration: 0.3 }}
              className="flex items-center justify-between gap-2 rounded-lg px-1.5 py-1.5"
            >
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className={cn(
                    "h-1.5 w-1.5 shrink-0 rounded-full",
                    s.enabled ? "bg-emerald-400" : "bg-slate-600",
                  )}
                />
                <span className="truncate text-sm text-foreground/85">{s.name}</span>
                <span
                  className={cn(
                    "hidden rounded px-1.5 py-0.5 text-[10px] font-medium sm:inline",
                    CATEGORY[s.category] ?? CATEGORY.system,
                  )}
                >
                  {s.category}
                </span>
              </div>
              <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                {s.cadence}
              </span>
            </motion.div>
          ))}
        </div>
      )}
    </Card>
  );
}
