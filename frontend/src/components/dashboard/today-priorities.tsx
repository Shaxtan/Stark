"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { ListChecks, AlertTriangle, CheckCircle2, ChevronRight } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { cn } from "@/lib/utils";

type Props = { delay?: number; className?: string };

const ACCENT: Record<string, { dot: string; chip: string }> = {
  rose: { dot: "bg-rose-400 shadow-[0_0_10px_1px_rgba(251,113,133,0.55)]", chip: "text-rose-300 bg-rose-400/10 ring-rose-400/20" },
  violet: { dot: "bg-violet-400 shadow-[0_0_10px_1px_rgba(139,92,246,0.55)]", chip: "text-violet-300 bg-violet-400/10 ring-violet-400/20" },
  cyan: { dot: "bg-cyan-400 shadow-[0_0_10px_1px_rgba(34,211,238,0.55)]", chip: "text-cyan-300 bg-cyan-400/10 ring-cyan-400/20" },
  amber: { dot: "bg-amber-400 shadow-[0_0_10px_1px_rgba(251,191,36,0.55)]", chip: "text-amber-300 bg-amber-400/10 ring-amber-400/20" },
  blue: { dot: "bg-blue-400 shadow-[0_0_10px_1px_rgba(59,130,246,0.55)]", chip: "text-blue-300 bg-blue-400/10 ring-blue-400/20" },
};

/** Today's Priorities — approvals, active goals, and top opportunities, ranked
 *  by urgency. Live from GET /dashboard/brief. Each row deep-links to its owner. */
export function TodayPriorities({ delay = 0, className }: Props) {
  const { data, error } = useApiResource(() => api.dashboardBrief());
  const items = data?.priorities ?? null;

  return (
    <Card delay={delay} hover={false} className={cn("flex h-full flex-col", className)}>
      <CardHeader>
        <div className="flex items-center gap-2">
          <ListChecks className="h-4 w-4 text-blue-300" />
          <CardTitle>Today’s Priorities</CardTitle>
        </div>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load priorities.
        </WidgetNotice>
      ) : !items ? (
        <div className="space-y-2.5">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-12 animate-pulse rounded-lg bg-white/[0.04]" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <WidgetNotice icon={CheckCircle2}>
          Nothing needs you right now. Set a goal to shape the day.
        </WidgetNotice>
      ) : (
        <div className="-mx-2 space-y-0.5">
          {items.map((p, i) => {
            const a = ACCENT[p.accent] ?? ACCENT.blue;
            const inner = (
              <>
                <span className={cn("h-2 w-2 shrink-0 rounded-full", a.dot)} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-foreground">
                      {p.title}
                    </span>
                    <span
                      className={cn(
                        "shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ring-1 ring-inset",
                        a.chip,
                      )}
                    >
                      {p.kind}
                    </span>
                  </div>
                  <p className="truncate text-xs text-muted-foreground">{p.detail}</p>
                </div>
                {p.href && (
                  <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
                )}
              </>
            );
            const rowClass =
              "group flex items-center gap-3 rounded-lg px-2 py-2.5 transition-colors hover:bg-white/[0.03]";
            return (
              <motion.div
                key={`${p.kind}-${p.id ?? i}`}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: delay + 0.05 * i, duration: 0.3 }}
              >
                {p.href ? (
                  <Link href={p.href} className={rowClass}>
                    {inner}
                  </Link>
                ) : (
                  <div className={rowClass}>{inner}</div>
                )}
              </motion.div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
