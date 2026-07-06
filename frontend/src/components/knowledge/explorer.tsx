"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import {
  Clock,
  Sparkles,
  BookMarked,
  Network,
  Search,
  AlertTriangle,
  ShieldCheck,
  GitBranch,
} from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { Input } from "@/components/ui/field";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { KnowledgeGraph } from "@/components/dashboard/knowledge-graph";
import { api, type EpisodeItem, type FactItem, type PlaybookItem } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime, cn } from "@/lib/utils";

type Tab = "episodic" | "semantic" | "procedural" | "graph";

const TABS: { id: Tab; label: string; icon: typeof Clock }[] = [
  { id: "episodic", label: "Episodic", icon: Clock },
  { id: "semantic", label: "Semantic facts", icon: Sparkles },
  { id: "procedural", label: "Playbooks", icon: BookMarked },
  { id: "graph", label: "Knowledge graph", icon: Network },
];

const KIND_TONE: Record<string, "blue" | "violet" | "emerald" | "amber" | "rose" | "neutral"> = {
  observation: "blue",
  action: "amber",
  outcome: "emerald",
  reflection: "violet",
};

export function KnowledgeExplorer() {
  const [tab, setTab] = useState<Tab>("episodic");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1.5">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors",
              tab === t.id
                ? "bg-white/10 text-foreground ring-1 ring-inset ring-white/15"
                : "text-muted-foreground hover:bg-white/5 hover:text-foreground",
            )}
          >
            <t.icon className="h-3.5 w-3.5" />
            {t.label}
          </button>
        ))}
      </div>

      {tab === "episodic" && <EpisodicTab />}
      {tab === "semantic" && <SemanticTab />}
      {tab === "procedural" && <ProceduralTab />}
      {tab === "graph" && <KnowledgeGraph />}
    </div>
  );
}

const KINDS = ["all", "observation", "action", "outcome", "reflection"] as const;

function EpisodicTab() {
  const [kind, setKind] = useState<(typeof KINDS)[number]>("all");
  const { data, error } = useApiResource(
    () => api.listEpisodes({ kind: kind === "all" ? undefined : kind, limit: 60 }),
    [kind],
  );

  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>Episodic timeline</CardTitle>
        <div className="flex flex-wrap gap-1">
          {KINDS.map((k) => (
            <button
              key={k}
              onClick={() => setKind(k)}
              className={cn(
                "rounded-full px-2.5 py-1 text-[11px] font-medium capitalize transition-colors",
                kind === k
                  ? "bg-white/10 text-foreground ring-1 ring-inset ring-white/15"
                  : "text-muted-foreground hover:bg-white/5",
              )}
            >
              {k}
            </button>
          ))}
        </div>
      </CardHeader>
      <ExplorerList<EpisodeItem>
        data={data}
        error={error}
        empty="No episodes recorded yet."
        render={(e, i) => (
          <Row key={e.id} i={i}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="mb-1 flex items-center gap-2">
                  <Badge tone={KIND_TONE[e.kind] ?? "neutral"}>{e.kind}</Badge>
                  {e.agent_name && (
                    <span className="text-[11px] text-muted-foreground">{e.agent_name}</span>
                  )}
                  <span className="text-[11px] text-muted-foreground/70">
                    importance {e.importance}
                  </span>
                </div>
                <p className="text-sm text-foreground/85">{e.content}</p>
              </div>
              <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                {relativeTime(e.created_at)}
              </span>
            </div>
          </Row>
        )}
      />
    </Card>
  );
}

function SemanticTab() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const { data, error } = useApiResource(
    () => api.listFacts({ q: query || undefined, limit: 60 }),
    [query],
  );

  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>Semantic facts</CardTitle>
        {data && (
          <Badge tone="neutral">
            {data.count} · {data.mode}
          </Badge>
        )}
      </CardHeader>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(q.trim());
        }}
        className="relative mb-3"
      >
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search facts (semantic when embeddings are configured)…"
          className="pl-9"
        />
      </form>
      <ExplorerList<FactItem>
        data={data?.results ?? null}
        error={error}
        empty="No facts yet — the reflection job distils them from episodes."
        render={(f, i) => (
          <Row key={f.id} i={i}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-sm text-foreground/90">{f.content}</p>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                  {f.subject && <Badge tone="violet">{f.subject}</Badge>}
                  {f.confidence != null && (
                    <span>confidence {(f.confidence * 100).toFixed(0)}%</span>
                  )}
                  <span className="inline-flex items-center gap-1">
                    <ShieldCheck className="h-3 w-3" />
                    {f.source_episode ? "provenance ✓" : "no provenance"}
                  </span>
                  {f.score != null && <span>· match {(f.score * 100).toFixed(0)}%</span>}
                </div>
              </div>
              <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                {relativeTime(f.created_at)}
              </span>
            </div>
          </Row>
        )}
      />
    </Card>
  );
}

function ProceduralTab() {
  const { data, error } = useApiResource(() => api.listPlaybooks());
  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>Procedural playbooks</CardTitle>
      </CardHeader>
      <ExplorerList<PlaybookItem>
        data={data}
        error={error}
        empty="No playbooks yet — the CEO saves proven plans here."
        render={(p, i) => (
          <Row key={p.id} i={i}>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <GitBranch className="h-4 w-4 text-emerald-300" />
                <span className="text-sm font-medium text-foreground">{p.name}</span>
                <Badge tone="emerald">v{p.version}</Badge>
                {p.agent_scope && <Badge tone="neutral">{p.agent_scope}</Badge>}
              </div>
              <span className="tabular text-[11px] text-muted-foreground">
                {relativeTime(p.created_at)}
              </span>
            </div>
            <pre className="mt-2 max-h-40 overflow-auto rounded-lg bg-black/30 p-2 text-[11px] text-muted-foreground">
              {JSON.stringify(p.steps, null, 2)}
            </pre>
          </Row>
        )}
      />
    </Card>
  );
}

/** Shared list-state renderer (loading / error / empty / rows). */
function ExplorerList<T>({
  data,
  error,
  empty,
  render,
}: {
  data: T[] | null;
  error: boolean;
  empty: string;
  render: (item: T, i: number) => React.ReactNode;
}) {
  if (error)
    return (
      <WidgetNotice icon={AlertTriangle} tone="error">
        Couldn’t load this view.
      </WidgetNotice>
    );
  if (!data)
    return (
      <div className="space-y-2">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="h-14 animate-pulse rounded-lg bg-white/[0.04]" />
        ))}
      </div>
    );
  if (data.length === 0) return <WidgetNotice icon={Sparkles}>{empty}</WidgetNotice>;
  return <div className="space-y-1.5">{data.map(render)}</div>;
}

function Row({ i, children }: { i: number; children: React.ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 5 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(i * 0.02, 0.3), duration: 0.3 }}
      className="rounded-lg border border-white/[0.05] bg-white/[0.015] p-3"
    >
      {children}
    </motion.div>
  );
}
