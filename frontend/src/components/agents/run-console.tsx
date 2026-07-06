"use client";

import { useState } from "react";
import { Play, Terminal } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { StatusPill } from "@/components/ui/status-pill";
import { api, type AgentLog } from "@/lib/api-client";
import { useRunLogStream } from "@/lib/sse";
import { runStatusKey } from "@/lib/agent-status";

const LEVEL_COLOR: Record<string, string> = {
  info: "text-slate-300",
  warning: "text-amber-300",
  error: "text-rose-300",
  debug: "text-slate-500",
};

/** Trigger a real run and tail its logs live over SSE. */
export function RunConsole({ agentId, onFinished }: { agentId: string; onFinished?: () => void }) {
  const [inputText, setInputText] = useState('{\n  "text": "hello world",\n  "query": "platform"\n}');
  const [runId, setRunId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "running" | string>("idle");
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [output, setOutput] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useRunLogStream(runId, {
    enabled: status === "running",
    onLog: (l) => setLogs((prev) => [...prev, l]),
    onEnd: async ({ status: final }) => {
      setStatus(final);
      try {
        const detail = await api.getRun(runId!);
        setOutput(detail.output);
      } catch {
        /* leave output null */
      }
      onFinished?.();
    },
  });

  async function trigger() {
    setError(null);
    let input: Record<string, unknown>;
    try {
      input = inputText.trim() ? JSON.parse(inputText) : {};
    } catch {
      setError("Input must be valid JSON.");
      return;
    }
    setBusy(true);
    setLogs([]);
    setOutput(null);
    try {
      const { run_id } = await api.runAgent(agentId, input);
      setRunId(run_id);
      setStatus("running");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start run.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card hover={false} className="flex flex-col">
      <CardHeader>
        <div>
          <CardTitle>Run</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Execute the agent and stream its logs live.
          </p>
        </div>
        {status !== "idle" && (
          <StatusPill
            status={runStatusKey(status)}
            label={status}
            pulse={status === "running"}
          />
        )}
      </CardHeader>

      <Field label="Input (JSON)">
        <Textarea value={inputText} onChange={(e) => setInputText(e.target.value)} rows={4} />
      </Field>
      {error && <p className="mt-2 text-xs text-rose-300">{error}</p>}

      <div className="mt-3">
        <Button variant="primary" size="md" onClick={trigger} disabled={busy || status === "running"}>
          <Play className="h-4 w-4" />
          {status === "running" ? "Running…" : "Run agent"}
        </Button>
      </div>

      {(logs.length > 0 || status === "running") && (
        <div className="mt-4">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
            <Terminal className="h-3.5 w-3.5" /> Live logs
          </div>
          <div className="max-h-64 overflow-y-auto rounded-xl bg-black/40 p-3 font-mono text-[11px] ring-1 ring-inset ring-white/10">
            {logs.map((l) => (
              <div key={l.id} className="flex gap-2">
                <span className="shrink-0 text-slate-600">
                  {new Date(l.created_at).toLocaleTimeString()}
                </span>
                <span className={`shrink-0 ${LEVEL_COLOR[l.level] ?? "text-slate-300"}`}>
                  {l.node ? `[${l.node}]` : ""}
                </span>
                <span className="text-slate-300">{l.message}</span>
              </div>
            ))}
            {status === "running" && <div className="mt-1 animate-pulse text-slate-500">▌</div>}
          </div>
        </div>
      )}

      {output && (
        <div className="mt-4">
          <div className="mb-1.5 text-xs text-muted-foreground">Output</div>
          <pre className="max-h-64 overflow-auto rounded-xl bg-black/40 p-3 font-mono text-[11px] text-slate-300 ring-1 ring-inset ring-white/10">
            {JSON.stringify(output, null, 2)}
          </pre>
        </div>
      )}
    </Card>
  );
}
