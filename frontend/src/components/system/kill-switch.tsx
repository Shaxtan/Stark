"use client";

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Power, PlayCircle, ShieldAlert, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { Input } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api-client";

/** Global kill switch (H-21) — live status + MFA-gated pause/resume.
 *  Renders a prominent banner when paused, a slim control when running. */
export function KillSwitch() {
  const [paused, setPaused] = useState<boolean | null>(null);
  const [open, setOpen] = useState(false);
  const [totp, setTotp] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.systemStatus().then((s) => setPaused(s.paused)).catch(() => setPaused(null));
  }, []);

  useEffect(() => refresh(), [refresh]);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const res = paused
        ? await api.resumeSystem(totp || undefined)
        : await api.killSystem(totp || undefined, reason || undefined);
      setPaused(res.paused);
      setOpen(false);
      setTotp("");
      setReason("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  if (paused == null) return null;

  return (
    <>
      {paused ? (
        <motion.div
          initial={{ opacity: 0, y: -6 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex flex-col gap-3 rounded-[20px] border border-rose-400/30 bg-rose-500/[0.08] p-4 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-rose-500/20 text-rose-300">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-semibold text-rose-200">System paused — kill switch engaged</div>
              <div className="text-xs text-rose-300/80">
                All agent execution, scheduled jobs, and external actions are halted.
              </div>
            </div>
          </div>
          <Button variant="success" size="sm" onClick={() => setOpen(true)}>
            <PlayCircle className="h-4 w-4" /> Resume system
          </Button>
        </motion.div>
      ) : (
        <div className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-2.5">
          <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_1px_rgba(52,211,153,0.6)]" />
            System running — all execution paths active
          </span>
          <Button variant="ghost" size="sm" onClick={() => setOpen(true)} className="text-rose-300 hover:text-rose-200">
            <Power className="h-3.5 w-3.5" /> Pause system
          </Button>
        </div>
      )}

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={paused ? "Resume system" : "Engage kill switch"}
        description={
          paused
            ? "Resume all agent execution, scheduled jobs, and external actions."
            : "Immediately halt all agent execution, scheduled jobs, and external actions."
        }
      >
        <div className="space-y-3">
          {!paused && (
            <Input
              placeholder="Reason (optional)"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          )}
          <Input
            inputMode="numeric"
            maxLength={6}
            placeholder="MFA code (required if you have MFA enabled)"
            value={totp}
            onChange={(e) => setTotp(e.target.value)}
          />
          {error && <p className="text-xs text-rose-300">{error}</p>}
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="ghost" size="md" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button
              variant={paused ? "success" : "danger"}
              size="md"
              onClick={confirm}
              disabled={busy}
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Power className="h-4 w-4" />}
              {paused ? "Resume" : "Engage kill switch"}
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
