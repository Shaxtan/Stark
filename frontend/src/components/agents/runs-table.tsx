"use client";

import { useState } from "react";
import { History } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { StatusPill, Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type AgentRunDetail } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { runStatusKey } from "@/lib/agent-status";

function duration(start: string, end: string | null): string {
  if (!end) return "—";
  const ms = new Date(end).getTime() - new Date(start).getTime();
  return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`;
}

/** Execution history for one agent, with a run-detail modal. */
export function RunsTable({ agentId, refreshKey }: { agentId: string; refreshKey: number }) {
  const { data, error, loading } = useApiResource(
    () => api.listAgentRuns(agentId),
    [agentId, refreshKey],
  );
  const [selected, setSelected] = useState<AgentRunDetail | null>(null);

  async function openRun(id: string) {
    setSelected(await api.getRun(id));
  }

  return (
    <Card hover={false}>
      <CardHeader>
        <div>
          <CardTitle>Execution history</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Recent runs (newest first).</p>
        </div>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={History} tone="error">
          Couldn’t load run history.
        </WidgetNotice>
      ) : loading || !data ? (
        <div className="h-24 animate-pulse rounded-xl bg-white/[0.04]" />
      ) : data.length === 0 ? (
        <WidgetNotice icon={History}>No runs yet — trigger one above.</WidgetNotice>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[11px] uppercase tracking-wide text-muted-foreground">
              <tr className="border-b border-white/[0.06]">
                <th className="py-2 pr-3 font-medium">Started</th>
                <th className="py-2 pr-3 font-medium">Trigger</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 pr-3 font-medium">Duration</th>
                <th className="py-2 pr-3 font-medium">Tokens</th>
                <th className="py-2 pr-3 font-medium">Cost</th>
              </tr>
            </thead>
            <tbody>
              {data.map((r) => (
                <tr
                  key={r.id}
                  onClick={() => openRun(r.id)}
                  className="cursor-pointer border-b border-white/[0.04] transition-colors hover:bg-white/[0.03]"
                >
                  <td className="py-2 pr-3 text-muted-foreground">
                    {new Date(r.started_at).toLocaleString()}
                  </td>
                  <td className="py-2 pr-3">
                    <Badge tone="neutral">{r.trigger}</Badge>
                  </td>
                  <td className="py-2 pr-3">
                    <StatusPill status={runStatusKey(r.status)} label={r.status} />
                  </td>
                  <td className="py-2 pr-3 tabular text-muted-foreground">
                    {duration(r.started_at, r.ended_at)}
                  </td>
                  <td className="py-2 pr-3 tabular text-muted-foreground">
                    {r.tokens_in + r.tokens_out}
                  </td>
                  <td className="py-2 pr-3 tabular text-muted-foreground">
                    ${r.cost_usd.toFixed(4)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title="Run detail"
        description={selected ? `${selected.status} · ${selected.trigger}` : ""}
        className="max-w-2xl"
      >
        {selected && (
          <div className="space-y-3 text-xs">
            {selected.error && (
              <div className="rounded-lg bg-rose-500/10 p-2 text-rose-300 ring-1 ring-inset ring-rose-400/20">
                {selected.error}
              </div>
            )}
            <div>
              <div className="mb-1 text-muted-foreground">Input</div>
              <pre className="overflow-auto rounded-lg bg-black/40 p-2 font-mono text-slate-300 ring-1 ring-inset ring-white/10">
                {JSON.stringify(selected.input, null, 2)}
              </pre>
            </div>
            <div>
              <div className="mb-1 text-muted-foreground">Output</div>
              <pre className="max-h-72 overflow-auto rounded-lg bg-black/40 p-2 font-mono text-slate-300 ring-1 ring-inset ring-white/10">
                {JSON.stringify(selected.output, null, 2)}
              </pre>
            </div>
            {selected.trace_id && (
              <p className="text-muted-foreground">Trace: {selected.trace_id}</p>
            )}
          </div>
        )}
      </Modal>
    </Card>
  );
}
