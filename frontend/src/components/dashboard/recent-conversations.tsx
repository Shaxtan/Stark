"use client";

import { AlertTriangle, Inbox, MessageSquare } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

/** Recent Conversations — correlated agent threads, live from GET /dashboard/conversations (Phase 2.7). */
export function RecentConversations({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.dashboardConversations());
  const conversations = data?.conversations ?? null;

  return (
    <Card delay={delay} className="flex h-full flex-col">
      <CardHeader>
        <div>
          <CardTitle>Recent Conversations</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Agent threads</p>
        </div>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load conversations.
        </WidgetNotice>
      ) : !conversations ? (
        <div className="space-y-1">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="flex gap-3 px-2 py-2.5">
              <div className="h-8 w-8 shrink-0 animate-pulse rounded-lg bg-white/[0.06]" />
              <div className="flex-1 space-y-1.5">
                <div className="h-3 w-1/3 animate-pulse rounded bg-white/[0.06]" />
                <div className="h-3 w-2/3 animate-pulse rounded bg-white/[0.04]" />
              </div>
            </div>
          ))}
        </div>
      ) : conversations.length === 0 ? (
        <WidgetNotice icon={Inbox}>No agent conversations yet.</WidgetNotice>
      ) : (
        <div className="space-y-1">
          {conversations.map((c) => (
            <button
              key={c.id}
              className="group flex w-full items-start gap-3 rounded-xl px-2 py-2.5 text-left transition-colors hover:bg-white/[0.03]"
            >
              <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/5 ring-1 ring-inset ring-white/10">
                <MessageSquare className="h-4 w-4 text-cyan-300" strokeWidth={1.75} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate text-sm font-semibold text-foreground">
                    {c.title}
                  </span>
                  {c.message_count > 1 && (
                    <span className="shrink-0 rounded-full bg-white/10 px-1.5 text-[10px] font-medium tabular text-muted-foreground">
                      {c.message_count}
                    </span>
                  )}
                  <span className="ml-auto shrink-0 text-[11px] text-muted-foreground">
                    {c.time}
                  </span>
                </div>
                <p className="truncate text-xs text-muted-foreground">{c.snippet}</p>
                {c.participants.length > 0 && (
                  <p className="mt-0.5 truncate text-[11px] text-muted-foreground/70">
                    {c.participants.join(" · ")}
                  </p>
                )}
              </div>
            </button>
          ))}
        </div>
      )}
    </Card>
  );
}
