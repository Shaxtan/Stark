"use client";

import { motion } from "framer-motion";
import { AlertTriangle, Clock } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const DOT: Record<string, string> = {
  blue: "bg-blue-400 shadow-[0_0_12px_2px_rgba(59,130,246,0.6)]",
  cyan: "bg-cyan-400 shadow-[0_0_12px_2px_rgba(34,211,238,0.6)]",
  emerald: "bg-emerald-400 shadow-[0_0_12px_2px_rgba(52,211,153,0.6)]",
  violet: "bg-violet-400 shadow-[0_0_12px_2px_rgba(139,92,246,0.6)]",
};

/** System Timeline — today's loop, live from GET /dashboard/timeline (Phase 2.6). */
export function SystemTimeline({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.dashboardTimeline());
  const events = data?.events ?? null;

  return (
    <Card delay={delay} className="flex h-full flex-col">
      <CardHeader>
        <div>
          <CardTitle>System Timeline</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Today’s loop</p>
        </div>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load the timeline.
        </WidgetNotice>
      ) : !events ? (
        <div className="space-y-4 pl-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="space-y-1.5">
              <div className="h-3 w-1/2 animate-pulse rounded bg-white/[0.06]" />
              <div className="h-3 w-3/4 animate-pulse rounded bg-white/[0.04]" />
            </div>
          ))}
        </div>
      ) : events.length === 0 ? (
        <WidgetNotice icon={Clock}>No activity yet today.</WidgetNotice>
      ) : (
        <div className="relative pl-4">
          <span className="absolute left-[5px] top-1 h-[calc(100%-1rem)] w-px bg-gradient-to-b from-white/15 to-transparent" />
          <div className="space-y-4">
            {events.map((t, i) => (
              <motion.div
                key={t.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: delay + 0.08 * i, duration: 0.35 }}
                className="relative"
              >
                <span
                  className={cn(
                    "absolute -left-4 top-1 h-2.5 w-2.5 rounded-full",
                    DOT[t.accent] ?? DOT.blue,
                  )}
                />
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-semibold text-foreground">
                    {t.title}
                  </span>
                  <span className="tabular text-[11px] text-muted-foreground">
                    {t.time}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">{t.detail}</p>
              </motion.div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
