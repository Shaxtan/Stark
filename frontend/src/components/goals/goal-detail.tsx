"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Check,
  Circle,
  Target,
  Link2,
  Briefcase,
  BrainCircuit,
  Crown,
  Activity,
  Send,
  Loader2,
  ListTodo,
} from "lucide-react";
import { Modal } from "@/components/ui/modal";
import { Progress } from "@/components/ui/progress";
import { Select } from "@/components/ui/field";
import { Badge } from "@/components/ui/status-pill";
import {
  api,
  GOAL_STATUSES,
  type GoalDetail as GoalDetailData,
  type Milestone,
} from "@/lib/api-client";

const LINK_META: { key: keyof GoalDetailData["links"]; label: string; icon: typeof Link2 }[] = [
  { key: "opportunities", label: "Opportunities", icon: Briefcase },
  { key: "memories", label: "Memories", icon: BrainCircuit },
  { key: "plans", label: "CEO plans", icon: Crown },
  { key: "runs", label: "Agent runs", icon: Activity },
  { key: "actions", label: "External actions", icon: Send },
];

/** Goal detail — full view with interactive milestones, status, links, tasks. */
export function GoalDetailModal({
  goalId,
  onClose,
  onChanged,
}: {
  goalId: string | null;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [goal, setGoal] = useState<GoalDetailData | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!goalId) return;
    const g = await api.getGoal(goalId);
    setGoal(g);
  }, [goalId]);

  useEffect(() => {
    setGoal(null);
    if (goalId) load();
  }, [goalId, load]);

  async function toggleMilestone(m: Milestone) {
    if (!goal) return;
    setBusy(true);
    const next = goal.milestones.map((x) =>
      x.id === m.id ? { id: x.id, title: x.title, done: !x.done, due: x.due } : { id: x.id, title: x.title, done: x.done, due: x.due },
    );
    try {
      await api.updateGoal(goal.id, { milestones: next });
      await load();
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(status: string) {
    if (!goal) return;
    setBusy(true);
    try {
      await api.updateGoal(goal.id, { status });
      await load();
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={!!goalId}
      onClose={onClose}
      title={goal?.title ?? "Goal"}
      description={goal?.description ?? undefined}
      className="max-w-2xl"
    >
      {!goal ? (
        <div className="space-y-3">
          <div className="h-4 w-1/2 animate-pulse rounded bg-white/[0.06]" />
          <div className="h-24 animate-pulse rounded-xl bg-white/[0.04]" />
        </div>
      ) : (
        <div className="space-y-5">
          {/* Progress + status */}
          <div className="flex items-center gap-4">
            <div className="flex-1">
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  <Target className="h-3.5 w-3.5" /> Progress
                </span>
                <span className="tabular font-semibold text-foreground">{goal.progress}%</span>
              </div>
              <Progress value={goal.progress} accent="violet" />
            </div>
            <div className="w-40">
              <Select
                value={goal.status}
                disabled={busy}
                onChange={(e) => changeStatus(e.target.value)}
              >
                {GOAL_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s.replace("_", " ")}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
            <Badge tone="violet">priority {goal.priority}</Badge>
            {goal.deadline && <Badge tone="amber">due {goal.deadline}</Badge>}
            <span className="capitalize">{goal.source}</span>
          </div>

          {/* Milestones */}
          {goal.milestones.length > 0 && (
            <section>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Milestones
              </h4>
              <div className="space-y-1">
                {goal.milestones.map((m) => (
                  <button
                    key={m.id}
                    onClick={() => toggleMilestone(m)}
                    disabled={busy}
                    className="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left transition-colors hover:bg-white/[0.03] disabled:opacity-60"
                  >
                    {m.done ? (
                      <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-emerald-400/20 text-emerald-300">
                        <Check className="h-3.5 w-3.5" />
                      </span>
                    ) : (
                      <Circle className="h-5 w-5 shrink-0 text-muted-foreground/50" strokeWidth={1.5} />
                    )}
                    <span
                      className={
                        m.done
                          ? "text-sm text-muted-foreground line-through"
                          : "text-sm text-foreground"
                      }
                    >
                      {m.title}
                    </span>
                  </button>
                ))}
              </div>
            </section>
          )}

          {/* Success criteria */}
          {goal.success_criteria.length > 0 && (
            <section>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Success criteria
              </h4>
              <ul className="space-y-1">
                {goal.success_criteria.map((c, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm text-foreground/85">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                    {c}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Linked entities */}
          <section>
            <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              <Link2 className="h-3.5 w-3.5" /> Linked
            </h4>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
              {LINK_META.map(({ key, label, icon: Icon }) => {
                const count = goal.links[key]?.length ?? 0;
                return (
                  <div
                    key={key}
                    className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-2.5 text-center"
                  >
                    <Icon className="mx-auto h-4 w-4 text-muted-foreground" strokeWidth={1.75} />
                    <div className="tabular mt-1 text-base font-bold text-foreground">{count}</div>
                    <div className="text-[10px] text-muted-foreground">{label}</div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Tasks */}
          <section>
            <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              <ListTodo className="h-3.5 w-3.5" /> Tasks ({goal.tasks.length})
            </h4>
            {goal.tasks.length === 0 ? (
              <p className="text-xs text-muted-foreground/70">
                No tasks yet — the CEO creates these as it decomposes the goal.
              </p>
            ) : (
              <div className="space-y-1">
                {goal.tasks.map((t) => (
                  <div
                    key={t.id}
                    className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-sm"
                  >
                    <span className="truncate text-foreground/85">{t.title}</span>
                    <div className="flex shrink-0 items-center gap-2 text-[11px] text-muted-foreground">
                      {t.assigned_agent_name && <span>{t.assigned_agent_name}</span>}
                      <Badge tone="neutral">{t.status}</Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {busy && (
            <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Saving…
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}
