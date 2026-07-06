"use client";

import { useState } from "react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import {
  api,
  type AgentDetail,
  type ModelInfo,
  type ToolInfo,
} from "@/lib/api-client";

interface Props {
  open: boolean;
  onClose: () => void;
  onSaved: (agent: AgentDetail) => void;
  models: ModelInfo[];
  tools: ToolInfo[];
  agent?: AgentDetail | null; // present → edit mode
}

/** Create or edit an agent — the platform's configuration surface. */
export function AgentForm({ open, onClose, onSaved, models, tools, agent }: Props) {
  const editing = Boolean(agent);
  const [name, setName] = useState(agent?.name ?? "");
  const [description, setDescription] = useState(agent?.description ?? "");
  const [model, setModel] = useState(agent?.model ?? "");
  const [type, setType] = useState(agent?.type ?? "tool");
  const [enabled, setEnabled] = useState(agent?.enabled ?? true);
  const [toolIds, setToolIds] = useState<string[]>(agent?.tools.map((t) => t.id) ?? []);
  const [configText, setConfigText] = useState(JSON.stringify(agent?.config ?? {}, null, 2));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleTool(id: string) {
    setToolIds((prev) => (prev.includes(id) ? prev.filter((t) => t !== id) : [...prev, id]));
  }

  async function submit() {
    setError(null);
    let config: Record<string, unknown>;
    try {
      config = configText.trim() ? JSON.parse(configText) : {};
    } catch {
      setError("Config must be valid JSON.");
      return;
    }
    setBusy(true);
    try {
      const saved = editing
        ? await api.updateAgent(agent!.id, {
            description,
            model: model || null,
            type,
            enabled,
            config,
            tool_ids: toolIds,
          })
        : await api.createAgent({
            name,
            type,
            description,
            model: model || null,
            enabled,
            config,
            tool_ids: toolIds,
          });
      onSaved(saved);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save agent.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? `Edit ${agent!.name}` : "Register agent"}
      description="Agents are configuration over the shared runtime — model, tools, and prompts."
    >
      <div className="space-y-4">
        {!editing && (
          <Field label="Name" hint="Lowercase, unique (e.g. career).">
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="career" />
          </Field>
        )}

        <Field label="Description">
          <Input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What this agent does"
          />
        </Field>

        <div className="grid grid-cols-2 gap-3">
          <Field label="Runtime type">
            <Select value={type} onChange={(e) => setType(e.target.value)}>
              <option value="tool">tool</option>
              <option value="react">react</option>
            </Select>
          </Field>
          <Field label="Model">
            <Select value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="">— none (deterministic) —</option>
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id} · {m.tier}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <Field label="Tools">
          <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-xl bg-white/[0.03] p-2 ring-1 ring-inset ring-white/10">
            {tools.map((t) => (
              <label
                key={t.id}
                className="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 hover:bg-white/[0.04]"
              >
                <input
                  type="checkbox"
                  checked={toolIds.includes(t.id)}
                  onChange={() => toggleTool(t.id)}
                  className="mt-0.5 accent-blue-500"
                />
                <span className="min-w-0">
                  <span className="text-xs font-medium text-foreground">{t.name}</span>
                  {t.side_effecting && (
                    <span className="ml-1.5 text-[10px] text-amber-300">side-effecting</span>
                  )}
                  <span className="block truncate text-[11px] text-muted-foreground">
                    {t.description}
                  </span>
                </span>
              </label>
            ))}
          </div>
        </Field>

        <Field label="Config (JSON)" hint="Optional — e.g. temperature, max_tokens.">
          <Textarea value={configText} onChange={(e) => setConfigText(e.target.value)} rows={3} />
        </Field>

        <label className="flex items-center gap-2 text-sm text-foreground">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
            className="accent-blue-500"
          />
          Enabled
        </label>

        {error && <p className="text-xs text-rose-300">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" size="md" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" size="md" onClick={submit} disabled={busy || (!editing && !name)}>
            {busy ? "Saving…" : editing ? "Save changes" : "Create agent"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
