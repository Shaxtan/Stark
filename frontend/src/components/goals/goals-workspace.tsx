"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { Plus, Target, AlertTriangle, CalendarDays, Flag } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { GoalForm } from "@/components/goals/goal-form";
import { GoalDetailModal } from "@/components/goals/goal-detail";
import { api, GOAL_STATUSES, type Goal } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const STATUS_TONE: Record<string, "blue" | "violet" | "emerald" | "amber" | "rose" | "neutral"> = {
  open: "blue",
  planning: "violet",
  in_progress: "amber",
  done: "emerald",
  failed: "rose",
  cancelled: "neutral",
};
const ACTIVE = new Set(["open", "planning", "in_progress"]);
const FILTERS = ["all", ...GOAL_STATUSES] as const;

export function GoalsWorkspace() {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const [refreshKey, setRefreshKey] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const { data, error } = useApiResource(() => api.listGoals({ limit: 100 }), [refreshKey]);
  const refresh = () => setRefreshKey((k) => k + 1);

  const goals = data ?? null;
  const filtered = goals
    ? filter === "all"
      ? goals
      : goals.filter((g) => g.status === filter)
    : null;

  const stats = goals
    ? {
        total: goals.length,
        active: goals.filter((g) => ACTIVE.has(g.status)).length,
        done: goals.filter((g) => g.status === "done").length,
        avg: goals.filter((g) => ACTIVE.has(g.status)).length
          ? Math.round(
              goals.filter((g) => ACTIVE.has(g.status)).reduce((s, g) => s + g.progress, 0) /
                goals.filter((g) => ACTIVE.has(g.status)).length,
            )
          : 0,
      }
    : null;

  return (
    <>
      <div className="flex flex-col gap-4">
        {/* Header row */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-1.5">
            {FILTERS.map((f) => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                className={cn(
                  "rounded-full px-3 py-1.5 text-xs font-medium capitalize transition-colors",
                  filter === f
                    ? "bg-white/10 text-foreground ring-1 ring-inset ring-white/15"
                    : "text-muted-foreground hover:bg-white/5 hover:text-foreground",
                )}
              >
                {f.replace("_", " ")}
              </button>
            ))}
          </div>
          <Button variant="primary" size="md" onClick={() => setFormOpen(true)}>
            <Plus className="h-4 w-4" /> New goal
          </Button>
        </div>

        {/* Stat strip */}
        {stats && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { label: "Total goals", value: stats.total, icon: Target, accent: "text-blue-300" },
              { label: "Active", value: stats.active, icon: Flag, accent: "text-amber-300" },
              { label: "Avg progress", value: `${stats.avg}%`, icon: CalendarDays, accent: "text-violet-300" },
              { label: "Completed", value: stats.done, icon: Target, accent: "text-emerald-300" },
            ].map((s, i) => (
              <Card key={s.label} delay={0.03 * i} hover={false} className="p-4">
                <s.icon className={cn("h-4 w-4", s.accent)} strokeWidth={1.75} />
                <div className="tabular mt-3 text-2xl font-bold text-foreground">{s.value}</div>
                <div className="text-xs text-muted-foreground">{s.label}</div>
              </Card>
            ))}
          </div>
        )}

        {/* Goals grid */}
        {error ? (
          <Card hover={false}>
            <WidgetNotice icon={AlertTriangle} tone="error">
              Couldn’t load goals.
            </WidgetNotice>
          </Card>
        ) : !filtered ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-40 animate-pulse rounded-[20px] bg-white/[0.04]" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <Card hover={false}>
            <WidgetNotice icon={Target}>
              {filter === "all"
                ? "No goals yet. Create your first long-term goal — the CEO will plan against it."
                : `No ${filter.replace("_", " ")} goals.`}
            </WidgetNotice>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {filtered.map((g, i) => (
              <GoalCard key={g.id} goal={g} delay={0.04 * i} onOpen={() => setDetailId(g.id)} />
            ))}
          </div>
        )}
      </div>

      <GoalForm open={formOpen} onClose={() => setFormOpen(false)} onCreated={refresh} />
      <GoalDetailModal goalId={detailId} onClose={() => setDetailId(null)} onChanged={refresh} />
    </>
  );
}

function GoalCard({ goal, delay, onOpen }: { goal: Goal; delay: number; onOpen: () => void }) {
  const doneMs = goal.milestones.filter((m) => m.done).length;
  return (
    <motion.button
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay, duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
      whileHover={{ y: -4 }}
      onClick={onOpen}
      className="hairline-top relative overflow-hidden rounded-[20px] glass p-5 text-left shadow-card transition-[box-shadow,border-color] duration-300 hover:border-white/15 hover:shadow-glow"
    >
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold leading-snug text-foreground">{goal.title}</h3>
        <Badge tone={STATUS_TONE[goal.status] ?? "neutral"}>
          {goal.status.replace("_", " ")}
        </Badge>
      </div>
      {goal.description && (
        <p className="mt-1.5 line-clamp-2 text-xs text-muted-foreground">{goal.description}</p>
      )}

      <div className="mt-4">
        <div className="mb-1 flex items-center justify-between text-[11px] text-muted-foreground">
          <span>Progress</span>
          <span className="tabular font-medium text-foreground">{goal.progress}%</span>
        </div>
        <Progress value={goal.progress} accent="violet" />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
        <span>priority {goal.priority}</span>
        {goal.deadline && <span>· due {goal.deadline}</span>}
        {goal.milestones.length > 0 && (
          <span>
            · {doneMs}/{goal.milestones.length} milestones
          </span>
        )}
        {goal.task_count > 0 && <span>· {goal.task_count} tasks</span>}
      </div>
    </motion.button>
  );
}
