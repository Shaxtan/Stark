"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { Target, AlertTriangle, Plus, ArrowRight } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const ACTIVE = new Set(["open", "planning", "in_progress"]);
const ACCENTS = ["blue", "violet", "cyan", "emerald"] as const;

/** Active Goals — the operator's live long-term goals with progress, from
 *  GET /goals. Deep-links to the full Goals workspace. */
export function ActiveGoals({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.listGoals({ limit: 50 }));
  const goals = data ? data.filter((g) => ACTIVE.has(g.status)).slice(0, 5) : null;

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Target className="h-4 w-4 text-violet-300" />
          <CardTitle>Active Goals</CardTitle>
        </div>
        <Link
          href="/goals"
          className="inline-flex items-center gap-1 text-[11px] text-muted-foreground transition-colors hover:text-foreground"
        >
          All goals <ArrowRight className="h-3 w-3" />
        </Link>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load goals.
        </WidgetNotice>
      ) : !goals ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <div className="h-3.5 w-2/3 animate-pulse rounded bg-white/[0.06]" />
              <div className="h-1.5 w-full animate-pulse rounded bg-white/[0.04]" />
            </div>
          ))}
        </div>
      ) : goals.length === 0 ? (
        <WidgetNotice icon={Plus}>
          No active goals yet.{" "}
          <Link href="/goals" className="text-blue-300 hover:underline">
            Create one
          </Link>
          .
        </WidgetNotice>
      ) : (
        <div className="space-y-3.5">
          {goals.map((g, i) => (
            <motion.div
              key={g.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: delay + 0.06 * i, duration: 0.3 }}
            >
              <Link href="/goals" className="group block">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-sm font-medium text-foreground group-hover:text-blue-200">
                    {g.title}
                  </span>
                  <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                    {g.progress}%
                  </span>
                </div>
                <div className="mt-1.5">
                  <Progress value={g.progress} accent={ACCENTS[i % ACCENTS.length]} />
                </div>
                <div className="mt-1 flex items-center gap-2 text-[11px] text-muted-foreground">
                  <span className="capitalize">{g.status.replace("_", " ")}</span>
                  {g.deadline && <span>· due {g.deadline}</span>}
                  {g.task_count > 0 && <span>· {g.task_count} tasks</span>}
                </div>
              </Link>
            </motion.div>
          ))}
        </div>
      )}
    </Card>
  );
}
