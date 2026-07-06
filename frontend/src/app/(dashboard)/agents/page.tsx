// Agents — the Agent Platform registry (Phase 3). Live from GET /agents.
"use client";

import { useState } from "react";
import Link from "next/link";
import { Bot, Plus, Wrench, Clock, AlertTriangle } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { StatusPill, Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { AgentForm } from "@/components/agents/agent-form";
import { api, type AgentDetail, type ModelInfo, type ToolInfo } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { agentStatusKey } from "@/lib/agent-status";

export default function AgentsPage() {
  const { data: agents, error, loading } = useApiResource(() => api.listAgents());
  const { data: models } = useApiResource(() => api.listModels());
  const { data: tools } = useApiResource(() => api.listTools());
  const [creating, setCreating] = useState(false);
  const [nonce, setNonce] = useState(0); // re-mount key to refetch after create

  return (
    <div key={nonce}>
      <PageHeading
        title="Agents"
        subtitle="The agent platform registry — every agent is configuration over one shared runtime."
        actions={
          <Button variant="primary" size="md" onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" />
            Register agent
          </Button>
        }
      />

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load agents. Check the API connection.
        </WidgetNotice>
      ) : loading || !agents ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Card key={i} hover={false} className="h-40 animate-pulse" />
          ))}
        </div>
      ) : agents.length === 0 ? (
        <WidgetNotice icon={Bot}>No agents yet — register your first one.</WidgetNotice>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {agents.map((a, i) => (
            <Card key={a.id} delay={0.05 * i} glow="blue" className="flex flex-col">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-blue-500/25 to-transparent ring-1 ring-inset ring-white/10">
                    <Bot className="h-5 w-5 text-blue-300" strokeWidth={1.75} />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-foreground">{a.name}</div>
                    <div className="text-xs text-muted-foreground">{a.type}</div>
                  </div>
                </div>
                <StatusPill status={agentStatusKey(a.status)} pulse={a.status === "running"} />
              </div>

              <p className="mt-3 line-clamp-2 min-h-[2rem] text-xs text-muted-foreground">
                {a.description ?? "No description."}
              </p>

              <div className="mt-3 flex flex-wrap gap-2">
                {a.model && <Badge tone="violet">{a.model}</Badge>}
                <Badge tone="neutral">
                  <Wrench className="h-3 w-3" /> {a.tool_count} tools
                </Badge>
                {!a.enabled && <Badge tone="rose">disabled</Badge>}
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3">
                <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
                  <Clock className="h-3 w-3" />
                  {a.last_run ? `last run ${a.last_run.status}` : "never run"}
                </span>
                <Link href={`/agents/${a.id}`}>
                  <Button variant="secondary" size="sm">
                    Open
                  </Button>
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}

      <AgentForm
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={() => setNonce((n) => n + 1)}
        models={(models as ModelInfo[]) ?? []}
        tools={(tools as ToolInfo[]) ?? []}
        agent={null as AgentDetail | null}
      />
    </div>
  );
}
