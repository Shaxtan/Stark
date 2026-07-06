// CEO — the autonomous orchestrator command center (Phase 5).
// Submit a goal → the CEO plans, delegates to specialist agents, merges, reflects.
// Also browse past orchestrations as execution graphs. Consumes only existing APIs.
"use client";

import { useEffect, useState } from "react";
import { Crown } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card } from "@/components/ui/card";
import { Badge, StatusPill } from "@/components/ui/status-pill";
import { Orchestrator } from "@/components/ceo/orchestrator";
import { ExecutionGraph } from "@/components/ceo/execution-graph";
import { IntelligencePanels } from "@/components/ceo/intelligence-panels";
import { ActionsPanel } from "@/components/ceo/actions-panel";
import { api, type RunGraph, type AgentLog } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { runStatusKey } from "@/lib/agent-status";
import { relativeTime } from "@/lib/utils";

export default function CeoPage() {
  const [nonce, setNonce] = useState(0);
  const { data: agents } = useApiResource(() => api.listAgents());
  const ceoId = agents?.find((a) => a.name === "ceo")?.id ?? null;

  const { data: runs } = useApiResource(
    () => (ceoId ? api.listAgentRuns(ceoId, 15) : Promise.resolve([])),
    [ceoId, nonce],
  );

  const [selected, setSelected] = useState<string | null>(null);
  const [graph, setGraph] = useState<RunGraph | null>(null);
  const [logs, setLogs] = useState<AgentLog[] | null>(null);

  useEffect(() => {
    if (!selected) return;
    let alive = true;
    setGraph(null);
    setLogs(null);
    api.runGraph(selected).then((g) => alive && setGraph(g)).catch(() => alive && setGraph(null));
    api.getRunLogs(selected).then((l) => alive && setLogs(l)).catch(() => alive && setLogs([]));
    return () => {
      alive = false;
    };
  }, [selected]);

  return (
    <div className="space-y-6">
      <PageHeading
        title="CEO Workspace"
        subtitle="Your persistent command center — every orchestration the CEO has run, its plan, delegated runs, reflection, reasoning history, and what it learned. Give it a new goal or revisit a past one."
        actions={
          <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:inline-flex">
            <Crown className="h-3.5 w-3.5" /> CEO agent
          </span>
        }
      />

      <Orchestrator ceoAgentId={ceoId} onRunComplete={() => setNonce((n) => n + 1)} />

      <div>
        <h2 className="text-lg font-semibold tracking-tight text-foreground">External actions</h2>
        <p className="mt-0.5 text-sm text-muted-foreground">
          Pending approvals, sent emails, and the external-action timeline (Gmail via the Policy Engine).
        </p>
      </div>
      <ActionsPanel nonce={nonce} />

      <div>
        <h2 className="text-lg font-semibold tracking-tight text-foreground">Intelligence &amp; autonomy</h2>
        <p className="mt-0.5 text-sm text-muted-foreground">
          Reflection timeline, knowledge consolidation, scheduler history, and the CEO decision log.
        </p>
      </div>
      <IntelligencePanels nonce={nonce} />

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        {/* Recent orchestrations */}
        <Card hover={false} className="h-fit">
          <h3 className="mb-2 text-sm font-semibold text-foreground">Recent orchestrations</h3>
          <div className="space-y-1">
            {!runs || runs.length === 0 ? (
              <p className="text-xs text-muted-foreground">No orchestration runs yet.</p>
            ) : (
              runs.map((r) => (
                <button
                  key={r.id}
                  onClick={() => setSelected(r.id)}
                  className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-white/[0.04] ${
                    selected === r.id ? "bg-white/[0.06]" : ""
                  }`}
                >
                  <StatusPill status={runStatusKey(r.status)} label="" />
                  <span className="min-w-0 flex-1 truncate text-xs text-foreground">{r.trigger}</span>
                  <Badge tone="neutral">${r.cost_usd.toFixed(3)}</Badge>
                  <span className="text-[11px] text-muted-foreground">{relativeTime(r.started_at)}</span>
                </button>
              ))
            )}
          </div>
        </Card>

        {/* Selected run's execution graph + reasoning history */}
        <div className="space-y-4">
          {selected && graph ? (
            <>
              <ExecutionGraph graph={graph} />

              {/* Reasoning history — the run's persisted logs */}
              <Card hover={false}>
                <h3 className="mb-3 text-sm font-semibold text-foreground">Reasoning history</h3>
                {!logs ? (
                  <div className="space-y-1.5">
                    {Array.from({ length: 5 }).map((_, i) => (
                      <div key={i} className="h-4 animate-pulse rounded bg-white/[0.04]" />
                    ))}
                  </div>
                ) : logs.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No log lines recorded for this run.</p>
                ) : (
                  <div className="max-h-80 space-y-1 overflow-auto font-mono text-[11px]">
                    {logs.map((l) => (
                      <div key={l.id} className="flex gap-2">
                        <span className="shrink-0 text-muted-foreground/60">
                          {new Date(l.created_at).toLocaleTimeString(undefined, {
                            hour: "2-digit",
                            minute: "2-digit",
                            second: "2-digit",
                          })}
                        </span>
                        {l.node && <span className="shrink-0 text-violet-300/80">[{l.node}]</span>}
                        <span
                          className={
                            l.level === "error"
                              ? "text-rose-300"
                              : l.level === "warning"
                                ? "text-amber-300"
                                : "text-foreground/80"
                          }
                        >
                          {l.message}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </>
          ) : (
            <Card hover={false}>
              <p className="py-10 text-center text-sm text-muted-foreground">
                Select a past orchestration to view its execution graph and reasoning history, or give the CEO a new goal above.
              </p>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
