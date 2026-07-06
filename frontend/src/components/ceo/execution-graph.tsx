// CEO execution graph — visualizes one orchestration run: plan, delegated agents,
// execution graph, reflection, tool usage, memory updates, timeline.
// Reuses the dashboard design system (Card/Badge/StatusPill). Data: GET /agents/runs/{id}/graph.
"use client";

import {
  GitBranch, ListChecks, Brain, Wrench, Database, CheckCircle2, XCircle, Crown, Clock,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge, StatusPill } from "@/components/ui/status-pill";
import { runStatusKey } from "@/lib/agent-status";
import { relativeTime } from "@/lib/utils";
import type { RunGraph } from "@/lib/api-client";

function Section({
  icon: Icon, title, children, count,
}: {
  icon: typeof GitBranch; title: string; count?: number; children: React.ReactNode;
}) {
  return (
    <div>
      <div className="mb-2 flex items-center gap-2">
        <Icon className="h-4 w-4 text-violet-300" />
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        {count !== undefined && <Badge tone="neutral">{count}</Badge>}
      </div>
      {children}
    </div>
  );
}

function durationMs(a: string, b: string | null): string {
  if (!b) return "";
  const ms = new Date(b).getTime() - new Date(a).getTime();
  if (Number.isNaN(ms) || ms < 0) return "";
  return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`;
}

/** run_ids of children whose execution window overlaps another child's — i.e.
 *  ran concurrently (delegate_parallel). */
function parallelSet(children: RunGraph["children"]): Set<string> {
  const iv = children.map((c) => ({
    id: c.run_id,
    s: new Date(c.started_at).getTime(),
    e: c.ended_at ? new Date(c.ended_at).getTime() : Date.now(),
  }));
  const par = new Set<string>();
  for (let i = 0; i < iv.length; i++) {
    for (let j = i + 1; j < iv.length; j++) {
      if (iv[i].s < iv[j].e && iv[j].s < iv[i].e) {
        par.add(iv[i].id);
        par.add(iv[j].id);
      }
    }
  }
  return par;
}

export function ExecutionGraph({ graph }: { graph: RunGraph }) {
  const { root, children, plan, reflection, tools_used, memory_updates } = graph;

  return (
    <div className="space-y-5">
      {/* Plan */}
      {plan && (
        <Section icon={ListChecks} title="Execution Plan" count={plan.subtasks.length}>
          <Card hover={false} className="space-y-3">
            <p className="text-sm text-foreground">{plan.goal}</p>
            <div className="flex flex-wrap gap-2">
              {plan.agents.map((a) => (
                <Badge key={a} tone="blue">{a}</Badge>
              ))}
              <Badge tone="neutral">est. ${plan.estimated_cost_usd.toFixed(4)}</Badge>
            </div>
            <ol className="space-y-1.5">
              {plan.subtasks.map((s) => (
                <li key={s.index} className="flex items-start gap-2 text-xs">
                  <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-violet-500/20 text-[10px] font-semibold text-violet-200">
                    {s.index + 1}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="font-medium text-foreground">{s.agent}</span>
                    <span className="text-muted-foreground"> — {s.title}</span>
                    {s.depends_on.length > 0 && (
                      <span className="text-[11px] text-amber-300/80"> · after {s.depends_on.map((d) => d + 1).join(", ")}</span>
                    )}
                  </span>
                </li>
              ))}
            </ol>
          </Card>
        </Section>
      )}

      {/* Execution graph: CEO → delegated agents */}
      <Section icon={GitBranch} title="Execution Graph" count={children.length}>
        <div className="space-y-2">
          {/* Root */}
          <Card hover={false} glow="violet" className="flex items-center gap-3">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-violet-500/30 to-transparent ring-1 ring-inset ring-white/10">
              <Crown className="h-4.5 w-4.5 text-violet-200" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-foreground">{root.agent}</span>
                <StatusPill status={runStatusKey(root.status)} label={root.status} />
                <span className="ml-auto text-[11px] text-muted-foreground">
                  {root.tokens_in + root.tokens_out} tok · ${graph.total_cost_usd.toFixed(4)}
                </span>
              </div>
            </div>
          </Card>

          {/* Delegated children */}
          {children.length === 0 ? (
            <p className="pl-6 text-xs text-muted-foreground">No agents were delegated to.</p>
          ) : (
            <div className="space-y-2 border-l border-white/10 pl-4">
              {(() => {
                const par = parallelSet(children);
                return children.map((c) => (
                <Card key={c.run_id} hover={false} className="flex items-start gap-3">
                  <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-blue-500/15 ring-1 ring-inset ring-white/10">
                    <GitBranch className="h-4 w-4 text-blue-300" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-foreground">{c.agent}</span>
                      <StatusPill status={runStatusKey(c.status)} label={c.status} />
                      {par.has(c.run_id) && <Badge tone="amber">parallel</Badge>}
                      <span className="ml-auto flex items-center gap-1 text-[11px] text-muted-foreground">
                        <Clock className="h-3 w-3" />{durationMs(c.started_at, c.ended_at)}
                      </span>
                    </div>
                    {c.summary && (
                      <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-muted-foreground">
                        {c.summary}
                      </p>
                    )}
                    <div className="mt-1 text-[11px] text-muted-foreground/70">
                      {c.tokens_in + c.tokens_out} tokens · ${c.cost_usd.toFixed(4)}
                    </div>
                  </div>
                </Card>
                ));
              })()}
            </div>
          )}
        </div>
      </Section>

      {/* Reflection */}
      {reflection && (
        <Section icon={Brain} title="Reflection">
          <Card hover={false} className="space-y-2">
            <div className="flex flex-wrap gap-2">
              <Badge tone={reflection.succeeded ? "emerald" : "rose"}>
                {reflection.succeeded ? "succeeded" : "failed"}
              </Badge>
              <Badge tone={reflection.complete ? "emerald" : "amber"}>
                {reflection.complete ? "complete" : "incomplete"}
              </Badge>
            </div>
            {reflection.worked.length > 0 && (
              <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                <span>Worked: {reflection.worked.join(", ")}</span>
              </p>
            )}
            {reflection.failed.length > 0 && (
              <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
                <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                <span>Failed: {reflection.failed.join(", ")}</span>
              </p>
            )}
            {reflection.notes && <p className="text-xs italic text-slate-300">“{reflection.notes}”</p>}
          </Card>
        </Section>
      )}

      {/* Tool usage + memory */}
      <div className="grid gap-4 sm:grid-cols-2">
        <Section icon={Wrench} title="Tool Usage" count={tools_used.length}>
          <div className="flex flex-wrap gap-1.5">
            {tools_used.length === 0 ? (
              <span className="text-xs text-muted-foreground">None recorded.</span>
            ) : (
              tools_used.map((t, i) => (
                <Badge key={`${t}-${i}`} tone="neutral" className="font-mono">{t}</Badge>
              ))
            )}
          </div>
        </Section>
        <Section icon={Database} title="Memory Updates" count={memory_updates.length}>
          {memory_updates.length === 0 ? (
            <span className="text-xs text-muted-foreground">No memory writes.</span>
          ) : (
            <ul className="space-y-1">
              {memory_updates.map((m, i) => (
                <li key={i} className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Database className="h-3 w-3 text-emerald-400" /> {m}
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      {/* Timeline */}
      <Section icon={Clock} title="Timeline">
        <div className="relative space-y-1 border-l border-white/10 pl-4">
          {[root, ...children].map((n) => (
            <div key={n.run_id} className="flex items-center gap-2 text-xs">
              <span className={`h-2 w-2 rounded-full ${n.status === "success" ? "bg-emerald-400" : n.status === "error" ? "bg-rose-400" : "bg-blue-400"}`} />
              <span className="font-medium text-foreground">{n.agent}</span>
              <span className="text-muted-foreground">{n.trigger}</span>
              <span className="ml-auto text-[11px] text-muted-foreground">{relativeTime(n.started_at)}</span>
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}
