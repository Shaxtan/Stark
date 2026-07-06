"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { BrainCircuit, AlertTriangle, ArrowRight, Sparkles } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";

/** Knowledge Growth — the learning surface: semantic facts, recent
 *  consolidations, and the CEO's latest reflections (Memory Highlights /
 *  Recent Reflections). Live from /dashboard/intelligence + /dashboard/knowledge-graph. */
export function KnowledgeGrowth({ delay = 0 }: { delay?: number }) {
  const intel = useApiResource(() => api.dashboardIntelligence());
  const graph = useApiResource(() => api.dashboardKnowledgeGraph());

  const error = intel.error && graph.error;
  const loading = !intel.data && !graph.data;
  const reflections = intel.data?.reflections ?? [];
  const consolidations = intel.data?.consolidations ?? [];
  const facts = graph.data?.total_facts ?? 0;

  const stats = [
    { label: "Facts", value: facts },
    { label: "Consolidated", value: consolidations.length },
    { label: "Reflections", value: reflections.length },
  ];

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <BrainCircuit className="h-4 w-4 text-violet-300" />
          <CardTitle>Knowledge Growth</CardTitle>
        </div>
        <Link
          href="/knowledge"
          className="inline-flex items-center gap-1 text-[11px] text-muted-foreground transition-colors hover:text-foreground"
        >
          Explore <ArrowRight className="h-3 w-3" />
        </Link>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load knowledge stats.
        </WidgetNotice>
      ) : loading ? (
        <div className="space-y-3">
          <div className="h-16 animate-pulse rounded-xl bg-white/[0.04]" />
          <div className="h-24 animate-pulse rounded-xl bg-white/[0.04]" />
        </div>
      ) : (
        <div className="flex flex-1 flex-col gap-4">
          <div className="grid grid-cols-3 gap-2">
            {stats.map((s) => (
              <div
                key={s.label}
                className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-center"
              >
                <div className="tabular text-xl font-bold text-foreground">
                  {s.value}
                </div>
                <div className="text-[11px] text-muted-foreground">{s.label}</div>
              </div>
            ))}
          </div>

          <div className="min-h-0 flex-1">
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              <Sparkles className="h-3 w-3" />
              Recent reflections
            </div>
            {reflections.length === 0 ? (
              <p className="text-[11px] text-muted-foreground/70">
                No reflections yet — the CEO records them as it learns.
              </p>
            ) : (
              <div className="space-y-1.5">
                {reflections.slice(0, 4).map((r, i) => (
                  <motion.div
                    key={r.id}
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: delay + 0.05 * i, duration: 0.3 }}
                    className="flex items-start justify-between gap-2"
                  >
                    <span className="min-w-0 truncate text-xs text-foreground/80">
                      {r.content}
                    </span>
                    <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                      {relativeTime(r.created_at)}
                    </span>
                  </motion.div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
