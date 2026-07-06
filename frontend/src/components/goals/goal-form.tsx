"use client";

import { useState } from "react";
import { Plus, Trash2, Loader2 } from "lucide-react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea, Select, Label } from "@/components/ui/field";
import { api, GOAL_STATUSES, type GoalInput } from "@/lib/api-client";

/** Create-goal modal — assembles the flat GoalInput the API accepts. */
export function GoalForm({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState(3);
  const [status, setStatus] = useState("open");
  const [deadline, setDeadline] = useState("");
  const [criteria, setCriteria] = useState("");
  const [milestones, setMilestones] = useState<string[]>([""]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setTitle("");
    setDescription("");
    setPriority(3);
    setStatus("open");
    setDeadline("");
    setCriteria("");
    setMilestones([""]);
    setError(null);
  }

  async function submit() {
    if (!title.trim()) {
      setError("A title is required.");
      return;
    }
    setSaving(true);
    setError(null);
    const body: GoalInput = {
      title: title.trim(),
      description: description.trim() || null,
      priority,
      status,
      deadline: deadline || null,
      success_criteria: criteria
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      milestones: milestones
        .map((m) => m.trim())
        .filter(Boolean)
        .map((m) => ({ title: m })),
    };
    try {
      await api.createGoal(body);
      reset();
      onCreated();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create goal.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="New goal" description="A long-term objective the CEO plans against.">
      <div className="space-y-4">
        <Field label="Title">
          <Input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Land a senior AI engineering role"
            autoFocus
          />
        </Field>

        <Field label="Description" hint="Optional — what success looks like and why it matters.">
          <Textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Context for the CEO…"
            className="font-sans"
          />
        </Field>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="Priority" hint="1 = highest">
            <Select value={priority} onChange={(e) => setPriority(Number(e.target.value))}>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Status">
            <Select value={status} onChange={(e) => setStatus(e.target.value)}>
              {GOAL_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s.replace("_", " ")}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Deadline">
            <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </Field>
        </div>

        <Field label="Success criteria" hint="One per line.">
          <Textarea
            value={criteria}
            onChange={(e) => setCriteria(e.target.value)}
            placeholder={"Signed offer\nComp ≥ target"}
            className="font-sans"
          />
        </Field>

        <div>
          <Label>Milestones</Label>
          <div className="space-y-2">
            {milestones.map((m, i) => (
              <div key={i} className="flex items-center gap-2">
                <Input
                  value={m}
                  onChange={(e) =>
                    setMilestones((prev) => prev.map((x, j) => (j === i ? e.target.value : x)))
                  }
                  placeholder={`Milestone ${i + 1}`}
                />
                {milestones.length > 1 && (
                  <button
                    onClick={() => setMilestones((prev) => prev.filter((_, j) => j !== i))}
                    className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-muted-foreground transition-colors hover:bg-white/5 hover:text-rose-300"
                    aria-label="Remove milestone"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
          <button
            onClick={() => setMilestones((prev) => [...prev, ""])}
            className="mt-2 inline-flex items-center gap-1 text-xs text-blue-300 transition-colors hover:text-blue-200"
          >
            <Plus className="h-3.5 w-3.5" /> Add milestone
          </button>
        </div>

        {error && <p className="text-xs text-rose-300">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" size="md" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" size="md" onClick={submit} disabled={saving}>
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
            Create goal
          </Button>
        </div>
      </div>
    </Modal>
  );
}
