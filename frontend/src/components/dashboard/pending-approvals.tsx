"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import {
  ShieldCheck,
  AlertTriangle,
  ArrowRight,
  Send,
  CheckCheck,
} from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";

/** Pending Approvals + Recent External Actions — the human-in-the-loop control
 *  surface, live from GET /dashboard/actions. Approvals deep-link to /approvals. */
export function PendingApprovals({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.dashboardActions());

  return (
    <Card delay={delay} hover={false} className="flex h-full flex-col">
      <CardHeader>
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-rose-300" />
          <CardTitle>Approvals & Actions</CardTitle>
        </div>
        <Link
          href="/approvals"
          className="inline-flex items-center gap-1 text-[11px] text-muted-foreground transition-colors hover:text-foreground"
        >
          Review <ArrowRight className="h-3 w-3" />
        </Link>
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">
          Couldn’t load approvals.
        </WidgetNotice>
      ) : !data ? (
        <div className="space-y-2.5">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-10 animate-pulse rounded-lg bg-white/[0.04]" />
          ))}
        </div>
      ) : (
        <div className="flex flex-1 flex-col gap-3">
          {/* Pending approvals */}
          {data.pending_approvals.length === 0 ? (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-400/15 bg-emerald-400/[0.04] px-3 py-2 text-xs text-emerald-300">
              <CheckCheck className="h-4 w-4" />
              No pending approvals — you’re all caught up.
            </div>
          ) : (
            <div className="space-y-1">
              {data.pending_approvals.slice(0, 4).map((a, i) => (
                <motion.div
                  key={a.id}
                  initial={{ opacity: 0, y: 5 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: delay + 0.05 * i, duration: 0.3 }}
                >
                  <Link
                    href="/approvals"
                    className="flex items-center justify-between gap-2 rounded-lg border border-rose-400/15 bg-rose-400/[0.03] px-3 py-2 transition-colors hover:bg-rose-400/[0.07]"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-foreground">
                        {a.action_type}
                      </div>
                      <div className="truncate text-[11px] text-muted-foreground">
                        {a.rationale ?? "Awaiting your decision"}
                      </div>
                    </div>
                    <span className="shrink-0 rounded bg-rose-400/10 px-1.5 py-0.5 text-[10px] font-medium uppercase text-rose-300">
                      {a.risk}
                    </span>
                  </Link>
                </motion.div>
              ))}
            </div>
          )}

          {/* Recent external actions */}
          <div className="mt-auto">
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              <Send className="h-3 w-3" />
              Recent external actions
            </div>
            {data.actions.length === 0 ? (
              <p className="text-[11px] text-muted-foreground/70">
                No external actions yet.
              </p>
            ) : (
              <div className="space-y-1">
                {data.actions.slice(0, 3).map((act, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between gap-2 text-xs"
                  >
                    <span className="min-w-0 truncate text-foreground/80">
                      <span
                        className={
                          act.sent ? "text-emerald-300" : "text-amber-300"
                        }
                      >
                        {act.sent ? "sent" : "queued"}
                      </span>{" "}
                      {act.summary || act.event}
                    </span>
                    <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                      {relativeTime(act.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
