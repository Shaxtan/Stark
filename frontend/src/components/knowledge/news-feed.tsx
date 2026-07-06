// Recent news cards — real data from GET /knowledge/news (News agent ingestion).
"use client";

import { AlertTriangle, ExternalLink, Newspaper } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { buttonVariants } from "@/components/ui/button";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";

/** Grid of ingested news articles rendered as cards (headline, publisher,
 *  published time, summary, Open Article). */
export function NewsFeed() {
  const { data, loading, error } = useApiResource(() => api.listNews(24));

  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {Array.from({ length: 4 }).map((_, i) => (
          <Card key={i} hover={false}>
            <div className="space-y-3">
              <div className="h-3 w-1/3 animate-pulse rounded bg-white/[0.06]" />
              <div className="h-4 w-4/5 animate-pulse rounded bg-white/[0.08]" />
              <div className="h-3 w-full animate-pulse rounded bg-white/[0.04]" />
              <div className="h-3 w-2/3 animate-pulse rounded bg-white/[0.04]" />
            </div>
          </Card>
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <Card hover={false}>
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load the news feed.
        </WidgetNotice>
      </Card>
    );
  }

  if (!data || data.length === 0) {
    return (
      <Card hover={false}>
        <WidgetNotice icon={Newspaper}>
          No news ingested yet. Run the News agent to populate the feed.
        </WidgetNotice>
      </Card>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {data.map((n, i) => {
        const when = relativeTime(n.published ?? n.created_at);
        return (
          <Card key={n.id} delay={0.04 * i} glow="violet" className="flex flex-col">
            <div className="flex items-start gap-3">
              <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-violet-500/25 to-transparent ring-1 ring-inset ring-white/10">
                <Newspaper className="h-5 w-5 text-violet-300" strokeWidth={1.75} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  {n.publisher && <Badge tone="blue">{n.publisher}</Badge>}
                  {when && (
                    <span className="tabular ml-auto text-[11px] text-muted-foreground">{when}</span>
                  )}
                </div>
                <h3 className="mt-2 line-clamp-2 text-sm font-semibold text-foreground">
                  {n.title}
                </h3>
                {n.summary && (
                  <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-muted-foreground">
                    {n.summary}
                  </p>
                )}
              </div>
            </div>
            <div className="mt-3 flex items-center justify-end border-t border-white/[0.06] pt-3">
              {n.url ? (
                <a
                  href={n.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={buttonVariants({ variant: "secondary", size: "sm" })}
                >
                  Open Article
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              ) : (
                <span className="text-[11px] text-muted-foreground">No link</span>
              )}
            </div>
          </Card>
        );
      })}
    </div>
  );
}
