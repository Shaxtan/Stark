// Tasks — the live work graph (Phase 8, Part 7). Real data from GET /tasks
// (the tasks the CEO/coordinator create as they decompose goals). Replaces demo.
"use client";

import { useState } from "react";
import Link from "next/link";
import { ListTodo, AlertTriangle, Target } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type Task } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { taskStatusKey } from "@/lib/agent-status";
import { relativeTime, cn } from "@/lib/utils";

const FILTERS = ["all", "queued", "dispatched", "running", "blocked", "done", "failed"] as const;

export default function TasksPage() {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const { data, error } = useApiResource(
    () => api.listTasks({ status: filter === "all" ? undefined : filter, limit: 100 }),
    [filter],
  );

  return (
    <>
      <PageHeading
        title="Tasks"
        subtitle="The live work graph — every task the CEO dispatches to a specialist agent as it decomposes your goals."
      />

      <div className="mb-4 flex flex-wrap gap-1.5">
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
            {f}
          </button>
        ))}
      </div>

      <Card delay={0} hover={false} className="p-0">
        <CardHeader className="p-5 pb-3">
          <CardTitle>Active &amp; recent tasks</CardTitle>
          {data && <StatusPill status="busy" label={`${data.length} total`} />}
        </CardHeader>

        {error ? (
          <WidgetNotice icon={AlertTriangle} tone="error">
            Couldn’t load tasks.
          </WidgetNotice>
        ) : !data ? (
          <div className="space-y-px">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="mx-5 my-2 h-12 animate-pulse rounded-lg bg-white/[0.04]" />
            ))}
          </div>
        ) : data.length === 0 ? (
          <WidgetNotice icon={Target} className="py-14">
            No tasks in the work graph yet. Give the{" "}
            <Link href="/ceo" className="text-blue-300 hover:underline">
              CEO
            </Link>{" "}
            a goal — it decomposes work into tasks here.
          </WidgetNotice>
        ) : (
          <div className="divide-y divide-white/[0.05]">
            {data.map((t: Task) => (
              <div
                key={t.id}
                className="flex flex-col gap-3 px-5 py-4 transition-colors hover:bg-white/[0.02] sm:flex-row sm:items-center"
              >
                <div className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-white/5 ring-1 ring-inset ring-white/10">
                  <ListTodo className="h-4 w-4 text-cyan-300" strokeWidth={1.75} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-semibold text-foreground">{t.title}</span>
                    {t.assigned_agent_name && (
                      <span className="text-[11px] text-muted-foreground">· {t.assigned_agent_name}</span>
                    )}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                    <Badge tone="neutral">priority {t.priority}</Badge>
                    {t.depends_on.length > 0 && <span>{t.depends_on.length} deps</span>}
                    {t.goal_id && <span>· part of a goal</span>}
                  </div>
                </div>
                <div className="flex items-center gap-3 sm:flex-col sm:items-end">
                  <StatusPill status={taskStatusKey(t.status)} pulse={t.status === "running"} />
                  <span className="tabular text-[11px] text-muted-foreground">
                    {relativeTime(t.created_at)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </>
  );
}
