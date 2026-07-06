// SSE hooks for live agent execution (Phase 3).
// EventSource sends the HttpOnly session cookie same-origin (via the Next proxy),
// so these streams are authenticated exactly like the REST calls.
"use client";

import { useEffect, useRef } from "react";
import type { AgentLog } from "@/lib/api-client";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";

export interface BusEvent {
  type: string;
  topic: string;
  sender: string;
  payload: Record<string, unknown>;
  created_at: string;
}

/**
 * Subscribe to the global bus event stream (events router `/stream`). Each live
 * event is delivered to `onEvent`. The connection auto-reconnects (EventSource)
 * and is closed on unmount. The latest `onEvent` is used without reconnecting.
 */
export function useEventStream(onEvent: (e: BusEvent) => void, enabled = true) {
  const cb = useRef(onEvent);
  cb.current = onEvent;

  useEffect(() => {
    if (!enabled) return;
    const es = new EventSource(`${API_BASE}/events/stream`, { withCredentials: true });
    es.addEventListener("event", (e) => {
      try {
        cb.current(JSON.parse((e as MessageEvent).data) as BusEvent);
      } catch {
        /* ignore malformed frame */
      }
    });
    // On error the browser reconnects automatically; keep the source open.
    return () => es.close();
  }, [enabled]);
}

interface RunLogStreamOptions {
  onLog: (log: AgentLog) => void;
  onEnd?: (info: { status: string }) => void;
  enabled?: boolean;
}

/**
 * Subscribe to a run's live log stream. New log lines arrive as `log` events;
 * the stream closes itself on an `end` event (run finished). Re-subscribes when
 * `runId` changes; cleans up on unmount.
 */
export function useRunLogStream(
  runId: string | null,
  { onLog, onEnd, enabled = true }: RunLogStreamOptions,
) {
  useEffect(() => {
    if (!runId || !enabled) return;
    const es = new EventSource(`${API_BASE}/agents/runs/${runId}/logs/stream`, {
      withCredentials: true,
    });

    es.addEventListener("log", (e) => {
      try {
        onLog(JSON.parse((e as MessageEvent).data) as AgentLog);
      } catch {
        /* ignore malformed frame */
      }
    });
    es.addEventListener("end", (e) => {
      try {
        onEnd?.(JSON.parse((e as MessageEvent).data));
      } catch {
        onEnd?.({ status: "unknown" });
      }
      es.close();
    });
    es.addEventListener("error", () => es.close());

    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, enabled]);
}
