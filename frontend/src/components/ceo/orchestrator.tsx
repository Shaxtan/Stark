// CEO Orchestrator — submit a goal, the CEO agent plans, delegates to specialists,
// merges, and reflects. Streams live logs, then renders the execution graph.
// Consumes only existing APIs: runAgent + SSE (useRunLogStream) + getRun + runGraph.
"use client";

import { useState } from "react";
import { Crown, Send, Terminal } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { StatusPill } from "@/components/ui/status-pill";
import { ExecutionGraph } from "@/components/ceo/execution-graph";
import { api, type AgentLog, type RunGraph } from "@/lib/api-client";
import { useRunLogStream } from "@/lib/sse";
import { runStatusKey } from "@/lib/agent-status";

const EXAMPLES = [
  "What are the latest AI industry trends, and how do they affect my career plan?",
  "Give me a morning briefing: top tech news plus my next career move.",
  "Research current job-market trends for backend engineers and advise me.",
];

export function Orchestrator({
  ceoAgentId,
  onRunComplete,
}: {
  ceoAgentId: string | null;
  onRunComplete?: () => void;
}) {
  const [text, setText] = useState("");
  const [runId, setRunId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "running" | string>("idle");
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [answer, setAnswer] = useState<string | null>(null);
  const [graph, setGraph] = useState<RunGraph | null>(null);
  const [error, setError] = useState<string | null>(null);

  useRunLogStream(runId, {
    enabled: status === "running",
    onLog: (l) => setLogs((prev) => [...prev, l]),
    onEnd: async ({ status: final }) => {
      setStatus(final);
      try {
        const [detail, g] = await Promise.all([api.getRun(runId!), api.runGraph(runId!)]);
        const out = detail.output as { summary?: string };
        setAnswer(out.summary ?? "(no answer returned)");
        setGraph(g);
        onRunComplete?.();
      } catch {
        setError("Run finished but the result could not be loaded.");
      }
    },
  });

  async function orchestrate(goal: string) {
    if (!ceoAgentId || status === "running" || !goal.trim()) return;
    setError(null);
    setLogs([]);
    setAnswer(null);
    setGraph(null);
    try {
      const { run_id } = await api.runAgent(ceoAgentId, { question: goal.trim() }, "ceo_ui");
      setRunId(run_id);
      setStatus("running");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start the orchestrator.");
      setStatus("idle");
    }
  }

  const running = status === "running";

  return (
    <div className="space-y-4">
      <Card hover={false} glow="violet" className="flex flex-col">
        <CardHeader>
          <div>
            <CardTitle>CEO Orchestrator</CardTitle>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Plans, delegates to specialist agents, merges results, and reflects.
            </p>
          </div>
          {status !== "idle" && (
            <StatusPill status={runStatusKey(status)} label={status} pulse={running} />
          )}
        </CardHeader>

        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <Button
              key={ex}
              variant="secondary"
              size="sm"
              onClick={() => {
                setText(ex);
                orchestrate(ex);
              }}
              disabled={running || !ceoAgentId}
            >
              {ex.length > 42 ? ex.slice(0, 42) + "…" : ex}
            </Button>
          ))}
        </div>

        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            orchestrate(text);
          }}
        >
          <Input
            placeholder="Give the CEO a goal…"
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={running || !ceoAgentId}
          />
          <Button variant="primary" size="md" type="submit" disabled={running || !text.trim() || !ceoAgentId}>
            <Crown className="h-4 w-4" />
            <Send className="h-4 w-4" />
          </Button>
        </form>

        {!ceoAgentId && (
          <p className="mt-2 text-xs text-amber-300">CEO agent not found — run the seed script.</p>
        )}
        {error && <p className="mt-2 text-xs text-rose-300">{error}</p>}

        {(running || logs.length > 0) && !answer && (
          <div className="mt-4">
            <div className="mb-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
              <Terminal className="h-3.5 w-3.5" /> Orchestrating…
            </div>
            <div className="max-h-48 overflow-y-auto rounded-xl bg-black/40 p-3 font-mono text-[11px] ring-1 ring-inset ring-white/10">
              {logs.map((l) => (
                <div key={l.id} className="text-slate-400">
                  {l.node ? `[${l.node}] ` : ""}
                  {l.message}
                </div>
              ))}
              {running && <div className="mt-1 animate-pulse text-slate-500">▌</div>}
            </div>
          </div>
        )}

        {answer && (
          <div className="mt-4">
            <div className="mb-1.5 text-xs text-muted-foreground">Final response</div>
            <div className="whitespace-pre-wrap rounded-xl bg-white/[0.03] p-4 text-sm leading-relaxed text-slate-200 ring-1 ring-inset ring-white/10">
              {answer}
            </div>
          </div>
        )}
      </Card>

      {graph && <ExecutionGraph graph={graph} />}
    </div>
  );
}
