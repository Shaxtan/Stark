// Approvals — HITL queue (MVP §14). Frozen action payload (H-03) reviewed before
// approving. Wired to api.listApprovals() / api.decideApproval() — no demo data.
"use client";

import { useCallback, useState } from "react";
import { ShieldCheck, Clock, Lock, Inbox, AlertTriangle, KeyRound } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { Input } from "@/components/ui/field";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, ApiError, type Approval } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const RISK_TONE: Record<string, "emerald" | "amber" | "rose"> = {
  auto: "emerald",
  approve: "amber",
  deny: "rose",
};

/** Render the frozen tool payload (e.g. a gmail_send: to / subject / body). */
function PayloadPreview({ payload }: { payload: Record<string, unknown> }) {
  const args = (payload?.args ?? {}) as Record<string, unknown>;
  const tool = String(payload?.tool ?? "");
  const keys = ["to", "cc", "subject", "body", "message_id"].filter((k) => args[k]);
  return (
    <div className="rounded-xl bg-white/[0.03] p-3 text-sm ring-1 ring-inset ring-white/[0.05]">
      <div className="mb-1.5 font-mono text-[11px] text-violet-300">{tool}</div>
      {keys.length === 0 ? (
        <pre className="overflow-x-auto text-xs text-muted-foreground">
          {JSON.stringify(args, null, 2)}
        </pre>
      ) : (
        keys.map((k) => (
          <div key={k} className="flex gap-2 py-0.5 text-xs">
            <span className="w-16 shrink-0 text-muted-foreground">{k}</span>
            <span className="min-w-0 flex-1 whitespace-pre-wrap break-words text-foreground/90">
              {String(args[k])}
            </span>
          </div>
        ))
      )}
    </div>
  );
}

export default function ApprovalsPage() {
  const [nonce, setNonce] = useState(0);
  const { data, loading, error } = useApiResource<Approval[]>(() => api.listApprovals(), [nonce]);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [totp, setTotp] = useState("");

  const decide = useCallback(
    async (id: string, decision: "approve" | "reject") => {
      setBusy(id);
      setMsg(null);
      try {
        const res = await api.decideApproval(id, decision, totp.trim() || undefined);
        setMsg({
          text:
            decision === "approve"
              ? res.executed
                ? "Approved and executed."
                : `Approved: ${res.detail}`
              : "Rejected.",
          ok: true,
        });
        setTotp("");
      } catch (e) {
        setMsg({ text: e instanceof ApiError ? e.message : "Decision failed.", ok: false });
      } finally {
        setBusy(null);
        setNonce((n) => n + 1);
      }
    },
    [totp],
  );

  const approvals = data ?? [];

  return (
    <>
      <PageHeading
        title="Approvals"
        subtitle="Human-in-the-loop gate. Review the frozen action payload and rationale before approving."
        actions={
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-400/10 px-3 py-1.5 text-xs font-medium text-amber-300 ring-1 ring-inset ring-amber-400/20">
            <Clock className="h-3.5 w-3.5" />
            {approvals.length} pending
          </span>
        }
      />

      {msg && (
        <p className={`text-xs ${msg.ok ? "text-emerald-300" : "text-rose-300"}`}>{msg.text}</p>
      )}

      {approvals.length > 0 && (
        <div className="flex items-center gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2">
          <KeyRound className="h-4 w-4 shrink-0 text-amber-300" />
          <span className="text-xs text-muted-foreground">
            MFA code (required if you have MFA enabled):
          </span>
          <Input
            inputMode="numeric"
            maxLength={6}
            placeholder="123456"
            value={totp}
            onChange={(e) => setTotp(e.target.value)}
            className="w-28"
          />
        </div>
      )}

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error">Couldn’t load approvals.</WidgetNotice>
      ) : loading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : approvals.length === 0 ? (
        <WidgetNotice icon={Inbox}>No pending approvals.</WidgetNotice>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {approvals.map((a, i) => (
            <Card key={a.id} delay={0.06 * i}>
              <CardHeader>
                <div className="flex items-center gap-3">
                  <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-violet-500/25 to-transparent ring-1 ring-inset ring-white/10">
                    <ShieldCheck className="h-5 w-5 text-violet-300" strokeWidth={1.75} />
                  </div>
                  <div>
                    <CardTitle className="font-mono text-[13px]">{a.action_type}</CardTitle>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {a.rationale ?? "Side-effecting action requested"}
                    </p>
                  </div>
                </div>
                <Badge tone={RISK_TONE[a.risk] ?? "amber"}>risk: {a.risk}</Badge>
              </CardHeader>

              <PayloadPreview payload={a.action_payload} />

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Lock className="h-3.5 w-3.5" /> Frozen payload · hash-verified on execute
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary" size="sm"
                    disabled={busy === a.id}
                    onClick={() => decide(a.id, "reject")}
                  >
                    Reject
                  </Button>
                  <Button
                    variant="success" size="sm"
                    disabled={busy === a.id}
                    onClick={() => decide(a.id, "approve")}
                  >
                    {busy === a.id ? "…" : "Approve"}
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
