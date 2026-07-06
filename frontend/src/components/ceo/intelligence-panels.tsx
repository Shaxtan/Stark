// CEO intelligence panels (Phase 6, Objective 6) — reflection timeline, knowledge
// consolidation events, scheduler history, and the CEO decision log.
// Data: GET /dashboard/intelligence. Reuses Card/Badge + relativeTime.
"use client";

import { Brain, Sparkles, CalendarClock, GitBranch } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge, StatusPill } from "@/components/ui/status-pill";
import { api, type DashboardIntelligence } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";
import { runStatusKey } from "@/lib/agent-status";

function Panel({
  icon: Icon, title, count, children,
}: {
  icon: typeof Brain; title: string; count: number; children: React.ReactNode;
}) {
  return (
    <Card hover={false} className="flex flex-col">
      <div className="mb-2 flex items-center gap-2">
        <Icon className="h-4 w-4 text-violet-300" />
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        <Badge tone="neutral">{count}</Badge>
      </div>
      <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1">{children}</div>
    </Card>
  );
}

const empty = (msg: string) => <p className="text-xs text-muted-foreground">{msg}</p>;

export function IntelligencePanels({ nonce = 0 }: { nonce?: number }) {
  const { data } = useApiResource<DashboardIntelligence>(
    () => api.dashboardIntelligence(),
    [nonce],
  );
  const d = data;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel icon={Sparkles} title="Knowledge Consolidation" count={d?.consolidations.length ?? 0}>
        {!d || d.consolidations.length === 0
          ? empty("No facts consolidated yet.")
          : d.consolidations.map((c, i) => (
              <div key={i} className="rounded-lg bg-white/[0.03] p-2 text-xs">
                <div className="flex items-center gap-2">
                  <Badge tone="emerald">fact</Badge>
                  {c.confidence != null && (
                    <span className="text-[11px] text-emerald-300">conf {c.confidence.toFixed(2)}</span>
                  )}
                  <span className="ml-auto text-[11px] text-muted-foreground">
                    {relativeTime(c.created_at)}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-muted-foreground">{c.content}</p>
              </div>
            ))}
      </Panel>

      <Panel icon={Brain} title="Reflection Timeline" count={d?.reflections.length ?? 0}>
        {!d || d.reflections.length === 0
          ? empty("No reflections yet.")
          : d.reflections.map((r) => (
              <div key={r.id} className="rounded-lg bg-white/[0.03] p-2 text-xs">
                <div className="flex items-center gap-2">
                  <Badge tone="violet">importance {r.importance}</Badge>
                  <span className="ml-auto text-[11px] text-muted-foreground">
                    {relativeTime(r.created_at)}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-muted-foreground">{r.content}</p>
              </div>
            ))}
      </Panel>

      <Panel icon={CalendarClock} title="Scheduler History" count={d?.scheduler.length ?? 0}>
        {!d || d.scheduler.length === 0
          ? empty("No scheduled runs yet.")
          : d.scheduler.map((s) => (
              <div key={s.run_id} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-white/[0.03]">
                <StatusPill status={runStatusKey(s.status)} label="" />
                <span className="font-medium text-foreground">{s.agent}</span>
                <span className="min-w-0 flex-1 truncate text-muted-foreground">
                  {s.schedule ?? "goal"}
                </span>
                <span className="text-[11px] text-muted-foreground">{relativeTime(s.started_at)}</span>
              </div>
            ))}
      </Panel>

      <Panel icon={GitBranch} title="CEO Decision Log" count={d?.decisions.length ?? 0}>
        {!d || d.decisions.length === 0
          ? empty("No decisions logged yet.")
          : d.decisions.map((dec, i) => (
              <div key={i} className="flex items-start gap-2 rounded-lg px-2 py-1.5 text-xs">
                <Badge tone={dec.event === "plan.created" ? "blue" : "violet"} className="font-mono">
                  {dec.event}
                </Badge>
                <span className="min-w-0 flex-1 text-muted-foreground">{dec.detail}</span>
                <span className="text-[11px] text-muted-foreground">{relativeTime(dec.created_at)}</span>
              </div>
            ))}
      </Panel>
    </div>
  );
}
