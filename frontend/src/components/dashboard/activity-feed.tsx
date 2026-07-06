"use client";

import { useCallback, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, ExternalLink, Inbox } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type FeedEvent } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { useEventStream, type BusEvent } from "@/lib/sse";
import { relativeTime } from "@/lib/utils";

function dotClass(status: string): string {
  if (status === "operational") return "bg-emerald-400";
  if (status === "busy") return "bg-blue-400";
  if (status === "paused") return "bg-amber-400";
  return "bg-rose-400";
}

const MAX_LIVE = 30;

const asText = (v: unknown): string | null => (typeof v === "string" && v ? v : null);

/** Map a live bus event to the feed-item shape the snapshot endpoint returns. */
function toFeedEvent(e: BusEvent, seq: number): FeedEvent {
  const ev = String(e.payload?.event ?? e.topic);
  const title = asText(e.payload?.title);
  const publisher = asText(e.payload?.publisher);
  const url = asText(e.payload?.url);
  const status =
    ev.includes("failed") || ev.includes("denied")
      ? "error"
      : ev.includes("finished") || ev.includes("success")
        ? "operational"
        : ev.includes("pending") || ev.includes("approval")
          ? "paused"
          : "busy";
  const message =
    title ??
    (ev === "run.finished"
      ? `run finished (${e.payload?.status ?? "ok"})`
      : ev === "run.failed"
        ? `run failed${e.payload?.error ? `: ${e.payload.error}` : ""}`
        : ev === "approvals.pending"
          ? `approval required (${e.payload?.risk ?? "approve"})`
          : ev.replace(/[._]/g, " "));
  let time = "";
  try {
    time = new Date(e.created_at).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    time = "";
  }
  return {
    id: `live-${seq}`,
    agent: e.sender.replace(/^agent:/, ""),
    topic: ev,
    message: String(message),
    time,
    status,
    created_at: e.created_at,
    title,
    publisher,
    url,
  };
}

/** Live Activity feed — snapshot via GET /dashboard/events, then live via SSE (/events/stream). */
export function ActivityFeed({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.dashboardEvents());
  const [live, setLive] = useState<FeedEvent[]>([]);

  const onEvent = useCallback((e: BusEvent) => {
    setLive((prev) => [toFeedEvent(e, prev.length + 1), ...prev].slice(0, MAX_LIVE));
  }, []);
  useEventStream(onEvent);

  const snapshot = data?.events ?? null;
  // Live events prepend the snapshot; show skeleton only until either arrives.
  const events =
    snapshot === null && live.length === 0 ? null : [...live, ...(snapshot ?? [])];

  return (
    <Card delay={delay} className="flex h-full flex-col">
      <CardHeader>
        <div>
          <CardTitle>Live Activity</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Agent event stream</p>
        </div>
        <StatusPill status="busy" label="Live" pulse />
      </CardHeader>

      {error && live.length === 0 ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load the activity stream.
        </WidgetNotice>
      ) : !events ? (
        <div className="space-y-1">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="flex gap-3 px-2 py-2">
              <span className="mt-1.5 h-2 w-2 animate-pulse rounded-full bg-white/[0.08]" />
              <div className="flex-1 space-y-1.5">
                <div className="h-3 w-1/3 animate-pulse rounded bg-white/[0.06]" />
                <div className="h-3 w-2/3 animate-pulse rounded bg-white/[0.04]" />
              </div>
            </div>
          ))}
        </div>
      ) : events.length === 0 ? (
        <WidgetNotice icon={Inbox}>No recent activity yet.</WidgetNotice>
      ) : (
        <div className="relative space-y-1">
          <span className="absolute left-[7px] top-1 h-[calc(100%-0.5rem)] w-px bg-white/[0.06]" />
          {events.map((e, i) => {
            const rel = relativeTime(e.created_at) || e.time;
            const motionProps = {
              initial: { opacity: 0, x: -8 },
              animate: { opacity: 1, x: 0 },
              transition: { delay: delay + 0.06 * i, duration: 0.35 },
            };
            const rowClass =
              "group relative flex gap-3 rounded-xl px-2 py-2 transition-colors hover:bg-white/[0.03]";
            const inner = (
              <>
                <span className="relative z-10 mt-1.5 grid h-3.5 w-3.5 place-items-center">
                  <span className={`h-2 w-2 rounded-full ${dotClass(e.status)}`} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-foreground">{e.agent}</span>
                    <Badge tone="neutral" className="font-mono">
                      {e.publisher ?? e.topic}
                    </Badge>
                    <span className="tabular ml-auto text-[11px] text-muted-foreground">{rel}</span>
                  </div>
                  <p className="mt-0.5 flex items-center gap-1 text-xs text-muted-foreground">
                    <span className="truncate">{e.message}</span>
                    {e.url && (
                      <ExternalLink className="h-3 w-3 shrink-0 opacity-0 transition-opacity group-hover:opacity-70" />
                    )}
                  </p>
                </div>
              </>
            );
            return e.url ? (
              <motion.a
                key={e.id}
                href={e.url}
                target="_blank"
                rel="noopener noreferrer"
                {...motionProps}
                className={`${rowClass} cursor-pointer`}
              >
                {inner}
              </motion.a>
            ) : (
              <motion.div key={e.id} {...motionProps} className={rowClass}>
                {inner}
              </motion.div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
