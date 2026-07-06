// Agent detail — configuration, prompts, execution, and history (Phase 3).
"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Bot, Pencil, Trash2, Wrench, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { AgentForm } from "@/components/agents/agent-form";
import { RunConsole } from "@/components/agents/run-console";
import { RunsTable } from "@/components/agents/runs-table";
import { PromptManager } from "@/components/agents/prompt-manager";
import { api, type ModelInfo, type ToolInfo } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { agentStatusKey } from "@/lib/agent-status";

export default function AgentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [nonce, setNonce] = useState(0);
  const [runsKey, setRunsKey] = useState(0);
  const [editing, setEditing] = useState(false);

  const { data: agent, error, loading } = useApiResource(() => api.getAgent(id), [id, nonce]);
  const { data: models } = useApiResource(() => api.listModels());
  const { data: tools } = useApiResource(() => api.listTools());

  async function remove() {
    if (!confirm(`Delete agent "${agent?.name}"? This cannot be undone.`)) return;
    await api.deleteAgent(id);
    router.push("/agents");
  }

  if (error) {
    return (
      <WidgetNotice icon={AlertTriangle} tone="error">
        Couldn’t load this agent. <Link href="/agents" className="underline">Back to agents</Link>
      </WidgetNotice>
    );
  }
  if (loading || !agent) {
    return <Card hover={false} className="h-40 animate-pulse" />;
  }

  return (
    <div className="space-y-4">
      <Link
        href="/agents"
        className="inline-flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Agents
      </Link>

      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <div className="grid h-12 w-12 place-items-center rounded-xl bg-gradient-to-br from-blue-500/25 to-transparent ring-1 ring-inset ring-white/10">
            <Bot className="h-6 w-6 text-blue-300" strokeWidth={1.75} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold tracking-tight text-foreground">{agent.name}</h1>
              <StatusPill status={agentStatusKey(agent.status)} pulse={agent.status === "running"} />
            </div>
            <p className="text-sm text-muted-foreground">{agent.description ?? "No description."}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="md" onClick={() => setEditing(true)}>
            <Pencil className="h-4 w-4" /> Edit
          </Button>
          <Button variant="danger" size="md" onClick={remove}>
            <Trash2 className="h-4 w-4" /> Delete
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          {/* Configuration */}
          <Card hover={false}>
            <CardHeader>
              <CardTitle>Configuration</CardTitle>
            </CardHeader>
            <dl className="space-y-2 text-xs">
              <Row label="Runtime type"><Badge tone="neutral">{agent.type}</Badge></Row>
              <Row label="Model">
                {agent.model ? <Badge tone="violet">{agent.model}</Badge> : <span className="text-muted-foreground">none (deterministic)</span>}
              </Row>
              <Row label="Enabled">
                <Badge tone={agent.enabled ? "emerald" : "rose"}>{agent.enabled ? "yes" : "no"}</Badge>
              </Row>
              <Row label="Tools">
                <span className="flex flex-wrap gap-1.5">
                  {agent.tools.length === 0 && <span className="text-muted-foreground">none</span>}
                  {agent.tools.map((t) => (
                    <Badge key={t.id} tone="neutral">
                      <Wrench className="h-3 w-3" /> {t.name}
                    </Badge>
                  ))}
                </span>
              </Row>
            </dl>
          </Card>

          <PromptManager agentId={id} />
        </div>

        <div className="space-y-4">
          <RunConsole
            agentId={id}
            onFinished={() => {
              setRunsKey((k) => k + 1);
              setNonce((n) => n + 1);
            }}
          />
          <RunsTable agentId={id} refreshKey={runsKey} />
        </div>
      </div>

      <AgentForm
        open={editing}
        onClose={() => setEditing(false)}
        onSaved={() => setNonce((n) => n + 1)}
        models={(models as ModelInfo[]) ?? []}
        tools={(tools as ToolInfo[]) ?? []}
        agent={agent}
      />
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-white/[0.04] pb-2 last:border-0 last:pb-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-foreground">{children}</dd>
    </div>
  );
}
