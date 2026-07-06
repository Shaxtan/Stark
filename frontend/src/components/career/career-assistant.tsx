"use client";

// Career Assistant — surfaces Resume, Resume Intelligence, Skill Gap, role/profile
// advice and learning steps by running the existing `career` agent (now Gemini-
// powered) and streaming its reasoning. Consumes only the existing /agents APIs.

import { useState } from "react";
import { Sparkles, Send, Terminal, FileText, Target, Compass, TrendingUp, GraduationCap } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { StatusPill } from "@/components/ui/status-pill";
import { api, type AgentLog } from "@/lib/api-client";
import { useRunLogStream } from "@/lib/sse";
import { runStatusKey } from "@/lib/agent-status";

interface QuickAction {
  key: string;
  label: string;
  icon: typeof FileText;
  question: string;
}

const QUICK_ACTIONS: QuickAction[] = [
  { key: "resume", label: "Review Résumé", icon: FileText,
    question: "Review my résumé and summarise its key strengths and the most important gaps." },
  { key: "intel", label: "Résumé Intelligence", icon: Sparkles,
    question: "Give a section-by-section assessment of my résumé: strengths, weaknesses, impact/quantification, and ATS keyword coverage, with concrete edits." },
  { key: "gap", label: "Skill Gap", icon: Target,
    question: "Analyse my skill gap for my target role: list the skills I have, the ones I am missing, and prioritised learning steps." },
  { key: "roles", label: "Suggest Roles", icon: Compass,
    question: "Based on my profile and skills, what roles suit me best and why?" },
  { key: "profile", label: "Improve Profile", icon: TrendingUp,
    question: "How can I strengthen my professional profile? Give concrete, prioritised actions." },
  { key: "learn", label: "Next Learning Steps", icon: GraduationCap,
    question: "Suggest my next learning steps to reach my career goals." },
];

export function CareerAssistant({ careerAgentId }: { careerAgentId: string | null }) {
  const [text, setText] = useState("");
  const [active, setActive] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "running" | string>("idle");
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [answer, setAnswer] = useState<string | null>(null);
  const [model, setModel] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useRunLogStream(runId, {
    enabled: status === "running",
    onLog: (l) => setLogs((prev) => [...prev, l]),
    onEnd: async ({ status: final }) => {
      setStatus(final);
      try {
        const detail = await api.getRun(runId!);
        const out = detail.output as { summary?: string; model_used?: string };
        setAnswer(out.summary ?? "(no answer returned)");
        setModel(out.model_used ?? null);
      } catch {
        setError("Run finished but the result could not be loaded.");
      }
    },
  });

  async function ask(question: string, key: string | null) {
    if (!careerAgentId || status === "running") return;
    setError(null);
    setActive(key);
    setLogs([]);
    setAnswer(null);
    setModel(null);
    try {
      const { run_id } = await api.runAgent(careerAgentId, { question }, "career_ui");
      setRunId(run_id);
      setStatus("running");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start the assistant.");
      setStatus("idle");
    }
  }

  const running = status === "running";

  return (
    <Card hover={false} glow="violet" className="flex flex-col">
      <CardHeader>
        <div>
          <CardTitle>Career Assistant</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Grounded in your résumé, skills, goals &amp; memory — powered by the Career agent.
          </p>
        </div>
        {status !== "idle" && (
          <StatusPill status={runStatusKey(status)} label={status} pulse={running} />
        )}
      </CardHeader>

      <div className="flex flex-wrap gap-2">
        {QUICK_ACTIONS.map((a) => (
          <Button
            key={a.key}
            variant={active === a.key && running ? "primary" : "secondary"}
            size="sm"
            onClick={() => ask(a.question, a.key)}
            disabled={running || !careerAgentId}
          >
            <a.icon className="h-3.5 w-3.5" />
            {a.label}
          </Button>
        ))}
      </div>

      <form
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) ask(text.trim(), null);
        }}
      >
        <Input
          placeholder="Ask anything about your career…"
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={running || !careerAgentId}
        />
        <Button variant="primary" size="md" type="submit" disabled={running || !text.trim() || !careerAgentId}>
          <Send className="h-4 w-4" />
        </Button>
      </form>

      {!careerAgentId && (
        <p className="mt-2 text-xs text-amber-300">Career agent not found — run the seed script.</p>
      )}
      {error && <p className="mt-2 text-xs text-rose-300">{error}</p>}

      {answer && (
        <div className="mt-4">
          <div className="mb-1.5 flex items-center justify-between text-xs text-muted-foreground">
            <span>Answer</span>
            {model && <span className="text-violet-300">{model}</span>}
          </div>
          <div className="whitespace-pre-wrap rounded-xl bg-white/[0.03] p-4 text-sm leading-relaxed text-slate-200 ring-1 ring-inset ring-white/10">
            {answer}
          </div>
        </div>
      )}

      {(running || logs.length > 0) && !answer && (
        <div className="mt-4">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
            <Terminal className="h-3.5 w-3.5" /> Thinking…
          </div>
          <div className="max-h-40 overflow-y-auto rounded-xl bg-black/40 p-3 font-mono text-[11px] ring-1 ring-inset ring-white/10">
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
    </Card>
  );
}
