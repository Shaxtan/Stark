"use client";

// Opportunities — list / filter / search / create / detail / status update.
// Consumes only the existing /opportunities CRUD API.

import { useMemo, useState } from "react";
import { Plus, Search, Briefcase, ExternalLink, AlertTriangle } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Badge } from "@/components/ui/status-pill";
import { Modal } from "@/components/ui/modal";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import {
  api,
  OPPORTUNITY_STATUSES,
  type Opportunity,
  type OpportunityInput,
} from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const STATUS_TONE: Record<string, "neutral" | "blue" | "violet" | "amber" | "emerald" | "rose"> = {
  discovered: "neutral",
  interested: "blue",
  applied: "violet",
  interviewing: "amber",
  offer: "emerald",
  rejected: "rose",
  closed: "neutral",
};

function pct(score: number | null): string {
  return score == null ? "—" : `${Math.round(score * 100)}%`;
}

export function OpportunitiesPanel({ onChange }: { onChange?: () => void }) {
  const [statusFilter, setStatusFilter] = useState("");
  const [q, setQ] = useState("");
  const [nonce, setNonce] = useState(0);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<Opportunity | null>(null);

  const { data, loading, error } = useApiResource(
    () => api.listOpportunities({ status: statusFilter || undefined, q: q || undefined, limit: 100 }),
    [statusFilter, q, nonce],
  );

  const refresh = () => {
    setNonce((n) => n + 1);
    onChange?.();
  };

  return (
    <Card hover={false} className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Briefcase className="h-4 w-4 text-blue-300" /> Opportunities
        </div>
        <Button variant="primary" size="sm" onClick={() => setCreating(true)}>
          <Plus className="h-3.5 w-3.5" /> Add
        </Button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-8"
            placeholder="Search title / company…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-40">
          <option value="">All statuses</option>
          {OPPORTUNITY_STATUSES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </Select>
      </div>

      <div className="mt-4 space-y-2">
        {error ? (
          <WidgetNotice icon={AlertTriangle} tone="error">Couldn’t load opportunities.</WidgetNotice>
        ) : loading || !data ? (
          Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="h-14 animate-pulse rounded-xl bg-white/[0.03]" />
          ))
        ) : data.length === 0 ? (
          <WidgetNotice icon={Briefcase}>No opportunities yet — add one or let the Career agent save them.</WidgetNotice>
        ) : (
          data.map((o) => (
            <button
              key={o.id}
              onClick={() => setSelected(o)}
              className="flex w-full items-center justify-between gap-3 rounded-xl bg-white/[0.03] p-3 text-left ring-1 ring-inset ring-white/[0.06] transition-colors hover:bg-white/[0.06]"
            >
              <div className="min-w-0">
                <div className="truncate text-sm font-medium text-foreground">{o.title}</div>
                <div className="truncate text-xs text-muted-foreground">
                  {[o.company, o.location].filter(Boolean).join(" · ") || "—"}
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <span className="text-xs tabular-nums text-muted-foreground">{pct(o.relevance_score)}</span>
                <Badge tone={STATUS_TONE[o.status] ?? "neutral"}>{o.status}</Badge>
              </div>
            </button>
          ))
        )}
      </div>

      <OpportunityCreateModal
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={() => { setCreating(false); refresh(); }}
      />
      <OpportunityDetailModal
        opportunity={selected}
        onClose={() => setSelected(null)}
        onChanged={(updated) => { setSelected(updated); refresh(); }}
      />
    </Card>
  );
}

function OpportunityCreateModal({
  open, onClose, onSaved,
}: { open: boolean; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<OpportunityInput>({ title: "", status: "discovered" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: keyof OpportunityInput, v: string) => setForm((f) => ({ ...f, [k]: v }));

  async function submit() {
    if (!form.title.trim()) { setErr("Title is required."); return; }
    setBusy(true); setErr(null);
    try {
      await api.createOpportunity({
        ...form,
        relevance_score: form.relevance_score != null && String(form.relevance_score) !== ""
          ? Number(form.relevance_score) : null,
      });
      setForm({ title: "", status: "discovered" });
      onSaved();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save.");
    } finally { setBusy(false); }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add opportunity" description="Track a new role.">
      <div className="space-y-3">
        <Field label="Title"><Input value={form.title} onChange={(e) => set("title", e.target.value)} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Company"><Input value={form.company ?? ""} onChange={(e) => set("company", e.target.value)} /></Field>
          <Field label="Location"><Input value={form.location ?? ""} onChange={(e) => set("location", e.target.value)} /></Field>
        </div>
        <Field label="URL"><Input value={form.url ?? ""} onChange={(e) => set("url", e.target.value)} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Status">
            <Select value={form.status} onChange={(e) => set("status", e.target.value)}>
              {OPPORTUNITY_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
          <Field label="Relevance (0–1)">
            <Input type="number" min="0" max="1" step="0.05"
              value={form.relevance_score ?? ""} onChange={(e) => set("relevance_score", e.target.value)} />
          </Field>
        </div>
        <Field label="Notes"><Textarea value={form.notes ?? ""} onChange={(e) => set("notes", e.target.value)} rows={2} /></Field>
        {err && <p className="text-xs text-rose-300">{err}</p>}
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" size="md" onClick={onClose}>Cancel</Button>
          <Button variant="primary" size="md" onClick={submit} disabled={busy}>{busy ? "Saving…" : "Save"}</Button>
        </div>
      </div>
    </Modal>
  );
}

function OpportunityDetailModal({
  opportunity, onClose, onChanged,
}: { opportunity: Opportunity | null; onClose: () => void; onChanged: (o: Opportunity) => void }) {
  const [busy, setBusy] = useState(false);
  const o = opportunity;
  const detailKeys = useMemo(() => (o ? Object.keys(o.details ?? {}) : []), [o]);
  if (!o) return null;

  async function changeStatus(status: string) {
    if (status === o!.status) return;
    setBusy(true);
    try { onChanged(await api.updateOpportunityStatus(o!.id, status)); }
    finally { setBusy(false); }
  }

  return (
    <Modal open={!!o} onClose={onClose} title={o.title} description={[o.company, o.location].filter(Boolean).join(" · ") || undefined}>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={STATUS_TONE[o.status] ?? "neutral"}>{o.status}</Badge>
          <Badge tone="neutral">relevance {pct(o.relevance_score)}</Badge>
          {o.source && <Badge tone="neutral">{o.source}</Badge>}
          {o.url && (
            <a href={o.url} target="_blank" rel="noreferrer"
               className="inline-flex items-center gap-1 text-xs text-blue-300 hover:underline">
              <ExternalLink className="h-3 w-3" /> Open posting
            </a>
          )}
        </div>

        <Field label="Advance status">
          <Select value={o.status} onChange={(e) => changeStatus(e.target.value)} disabled={busy}>
            {OPPORTUNITY_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        </Field>

        {o.description && (
          <div>
            <div className="mb-1 text-xs text-muted-foreground">Description</div>
            <p className="whitespace-pre-wrap text-sm text-slate-300">{o.description}</p>
          </div>
        )}
        {o.notes && (
          <div>
            <div className="mb-1 text-xs text-muted-foreground">Notes</div>
            <p className="whitespace-pre-wrap text-sm text-slate-300">{o.notes}</p>
          </div>
        )}
        {detailKeys.length > 0 && (
          <div>
            <div className="mb-1 text-xs text-muted-foreground">Details</div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
              {detailKeys.map((k) => (
                <div key={k} className="contents">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="truncate text-slate-300">{String(o.details[k])}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
      </div>
    </Modal>
  );
}
