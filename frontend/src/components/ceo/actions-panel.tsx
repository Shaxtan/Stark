// External Actions panel (Phase 7, Part 7) — pending approvals, sent emails,
// and the external-action timeline. Data: GET /dashboard/actions. Reuses cards.
"use client";

import Link from "next/link";
import { Send, ShieldAlert, Mail, Activity } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { api, type DashboardActions } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";

export function ActionsPanel({ nonce = 0 }: { nonce?: number }) {
  const { data } = useApiResource<DashboardActions>(() => api.dashboardActions(), [nonce]);
  const d = data;
  const pending = d?.pending_approvals ?? [];
  const sent = (d?.actions ?? []).filter((a) => a.sent);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {/* Pending approvals → link to the HITL queue */}
      <Card hover={false} glow={pending.length > 0 ? "violet" : "none"}>
        <div className="mb-2 flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-amber-300" />
          <h3 className="text-sm font-semibold text-foreground">Pending Approvals</h3>
          <Badge tone={pending.length > 0 ? "amber" : "neutral"}>{pending.length}</Badge>
          <Link
            href="/approvals"
            className="ml-auto text-[11px] text-blue-300 hover:text-blue-200"
          >
            Review →
          </Link>
        </div>
        <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
          {pending.length === 0 ? (
            <p className="text-xs text-muted-foreground">No actions awaiting approval.</p>
          ) : (
            pending.map((a) => {
              const args = (a.action_payload?.args ?? {}) as Record<string, unknown>;
              return (
                <div key={a.id} className="rounded-lg bg-white/[0.03] p-2 text-xs">
                  <div className="flex items-center gap-2">
                    <Badge tone="amber" className="font-mono">{a.action_type}</Badge>
                    <span className="ml-auto text-[11px] text-muted-foreground">
                      {relativeTime(a.created_at)}
                    </span>
                  </div>
                  {Boolean(args.to || args.subject) && (
                    <p className="mt-1 truncate text-muted-foreground">
                      {String(args.to ?? "")}{args.subject ? ` — ${String(args.subject)}` : ""}
                    </p>
                  )}
                </div>
              );
            })
          )}
        </div>
      </Card>

      {/* Sent emails + external-action timeline */}
      <Card hover={false}>
        <div className="mb-2 flex items-center gap-2">
          <Send className="h-4 w-4 text-emerald-300" />
          <h3 className="text-sm font-semibold text-foreground">Sent Emails</h3>
          <Badge tone="emerald">{d?.sent_count ?? 0}</Badge>
          <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-muted-foreground">
            <Activity className="h-3 w-3" /> {d?.actions.length ?? 0} actions
          </span>
        </div>
        <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
          {(d?.actions.length ?? 0) === 0 ? (
            <p className="text-xs text-muted-foreground">No external actions yet.</p>
          ) : (
            d!.actions.map((a, i) => (
              <div key={i} className="flex items-start gap-2 rounded-lg px-2 py-1.5 text-xs">
                <Mail className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${a.sent ? "text-emerald-400" : "text-muted-foreground"}`} />
                <span className="min-w-0 flex-1 text-muted-foreground">{a.summary || a.event}</span>
                <span className="text-[11px] text-muted-foreground">{relativeTime(a.created_at)}</span>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
}
