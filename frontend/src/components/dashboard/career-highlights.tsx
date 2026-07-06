"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { Briefcase, AlertTriangle, ArrowRight, Compass } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const STATUS_TONE: Record<string, "blue" | "violet" | "emerald" | "amber" | "rose" | "neutral"> = {
  discovered: "neutral",
  interested: "blue",
  applied: "violet",
  interviewing: "amber",
  offer: "emerald",
  rejected: "rose",
  closed: "neutral",
};

/** Career Opportunities — the top of the pipeline by relevance, from
 *  GET /opportunities. Deep-links to the Career workspace. */
export function CareerHighlights({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.listOpportunities({ limit: 5 }));

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Briefcase className="h-4 w-4 text-cyan-300" />
          <CardTitle>Career Opportunities</CardTitle>
        </div>
        <Link
          href="/career"
          className="inline-flex items-center gap-1 text-[11px] text-muted-foreground transition-colors hover:text-foreground"
        >
          Pipeline <ArrowRight className="h-3 w-3" />
        </Link>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load opportunities.
        </WidgetNotice>
      ) : !data ? (
        <div className="space-y-2.5">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-11 animate-pulse rounded-lg bg-white/[0.04]" />
          ))}
        </div>
      ) : data.length === 0 ? (
        <WidgetNotice icon={Compass}>No opportunities tracked yet.</WidgetNotice>
      ) : (
        <div className="space-y-1">
          {data.slice(0, 5).map((o, i) => (
            <motion.div
              key={o.id}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: delay + 0.05 * i, duration: 0.3 }}
            >
              <Link
                href="/career"
                className="flex items-center justify-between gap-2 rounded-lg px-1.5 py-2 transition-colors hover:bg-white/[0.03]"
              >
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-foreground">
                    {o.title}
                  </div>
                  <div className="truncate text-[11px] text-muted-foreground">
                    {o.company ?? "—"}
                    {o.location ? ` · ${o.location}` : ""}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {o.relevance_score != null && (
                    <span className="tabular text-[11px] text-muted-foreground">
                      {Math.round(o.relevance_score * 100)}%
                    </span>
                  )}
                  <Badge tone={STATUS_TONE[o.status] ?? "neutral"}>{o.status}</Badge>
                </div>
              </Link>
            </motion.div>
          ))}
        </div>
      )}
    </Card>
  );
}
