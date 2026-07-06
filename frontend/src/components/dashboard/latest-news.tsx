"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { Newspaper, AlertTriangle, ArrowRight, ExternalLink } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";

/** Latest News — freshly ingested articles, live from GET /knowledge/news. */
export function LatestNews({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.listNews(6));

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Newspaper className="h-4 w-4 text-emerald-300" />
          <CardTitle>Latest News</CardTitle>
        </div>
        <Link
          href="/knowledge"
          className="inline-flex items-center gap-1 text-[11px] text-muted-foreground transition-colors hover:text-foreground"
        >
          Knowledge <ArrowRight className="h-3 w-3" />
        </Link>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load news.
        </WidgetNotice>
      ) : !data ? (
        <div className="space-y-2.5">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-10 animate-pulse rounded-lg bg-white/[0.04]" />
          ))}
        </div>
      ) : data.length === 0 ? (
        <WidgetNotice icon={Newspaper}>
          No articles ingested yet — the News agent fills this hourly.
        </WidgetNotice>
      ) : (
        <div className="space-y-0.5">
          {data.slice(0, 6).map((n, i) => {
            const rowClass =
              "group flex items-start gap-2 rounded-lg px-1.5 py-2 transition-colors hover:bg-white/[0.03]";
            const inner = (
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-sm text-foreground/90 group-hover:text-emerald-200">
                    {n.title}
                  </span>
                  {n.url && (
                    <ExternalLink className="h-3 w-3 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
                  )}
                </div>
                <div className="text-[11px] text-muted-foreground">
                  {n.publisher ?? "—"}
                  {" · "}
                  {relativeTime(n.published ?? n.created_at)}
                </div>
              </div>
            );
            return (
              <motion.div
                key={n.id}
                initial={{ opacity: 0, y: 5 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: delay + 0.04 * i, duration: 0.3 }}
              >
                {n.url ? (
                  <a href={n.url} target="_blank" rel="noreferrer" className={rowClass}>
                    {inner}
                  </a>
                ) : (
                  <div className={rowClass}>{inner}</div>
                )}
              </motion.div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
