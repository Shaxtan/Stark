"use client";

import { useState } from "react";
import { Check, Plus, FileText } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/status-pill";
import { Field, Input, Textarea } from "@/components/ui/field";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type Prompt } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

/** Versioned prompt management for one agent. */
export function PromptManager({ agentId }: { agentId: string }) {
  const [nonce, setNonce] = useState(0);
  const { data, error, loading } = useApiResource(() => api.listPrompts(agentId), [agentId, nonce]);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("system");
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);

  async function create() {
    if (!content.trim()) return;
    setBusy(true);
    try {
      await api.createPrompt(agentId, { name, content, activate: true });
      setContent("");
      setAdding(false);
      setNonce((n) => n + 1);
    } finally {
      setBusy(false);
    }
  }

  async function activate(id: string) {
    await api.activatePrompt(id);
    setNonce((n) => n + 1);
  }

  return (
    <Card hover={false}>
      <CardHeader>
        <div>
          <CardTitle>Prompts</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Versioned — one active per name.</p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => setAdding((v) => !v)}>
          <Plus className="h-3.5 w-3.5" />
          New version
        </Button>
      </CardHeader>

      {adding && (
        <div className="mb-4 space-y-3 rounded-xl bg-white/[0.03] p-3 ring-1 ring-inset ring-white/10">
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="system" />
          </Field>
          <Field label="Content">
            <Textarea value={content} onChange={(e) => setContent(e.target.value)} rows={4} />
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setAdding(false)} disabled={busy}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={create} disabled={busy || !content.trim()}>
              {busy ? "Saving…" : "Save & activate"}
            </Button>
          </div>
        </div>
      )}

      {error ? (
        <WidgetNotice icon={FileText} tone="error">
          Couldn’t load prompts.
        </WidgetNotice>
      ) : loading || !data ? (
        <div className="h-16 animate-pulse rounded-xl bg-white/[0.04]" />
      ) : data.length === 0 ? (
        <WidgetNotice icon={FileText}>No prompts yet.</WidgetNotice>
      ) : (
        <div className="space-y-2">
          {data.map((p: Prompt) => (
            <div
              key={p.id}
              className="rounded-xl bg-white/[0.03] p-3 ring-1 ring-inset ring-white/10"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-foreground">{p.name}</span>
                  <Badge tone="neutral">v{p.version}</Badge>
                  {p.is_active && (
                    <Badge tone="emerald">
                      <Check className="h-3 w-3" /> active
                    </Badge>
                  )}
                </div>
                {!p.is_active && (
                  <Button variant="ghost" size="sm" onClick={() => activate(p.id)}>
                    Activate
                  </Button>
                )}
              </div>
              <p className="mt-1.5 line-clamp-2 text-xs text-muted-foreground">{p.content}</p>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
