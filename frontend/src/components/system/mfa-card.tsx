"use client";

import { useEffect, useState } from "react";
import { KeyRound, ShieldCheck, Copy, Check, Loader2 } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api-client";

/** MFA / TOTP enrolment (H-21). Reads /auth/me for current state; enrols via
 *  /auth/mfa/setup → /auth/mfa/activate; disables via /auth/mfa/disable. */
export function MfaCard() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [uri, setUri] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);

  useEffect(() => {
    api.me().then((u) => setEnabled(u.totp_enabled)).catch(() => setEnabled(false));
  }, []);

  async function beginSetup() {
    setBusy(true);
    setMsg(null);
    try {
      const s = await api.mfaSetup();
      setSecret(s.secret);
      setUri(s.otpauth_uri);
    } catch (e) {
      setMsg({ text: e instanceof ApiError ? e.message : "Setup failed.", ok: false });
    } finally {
      setBusy(false);
    }
  }

  async function activate() {
    setBusy(true);
    setMsg(null);
    try {
      await api.mfaActivate(code.trim());
      setEnabled(true);
      setSecret(null);
      setUri(null);
      setCode("");
      setMsg({ text: "MFA enabled — you’ll need a code at login and for approvals.", ok: true });
    } catch (e) {
      setMsg({ text: e instanceof ApiError ? e.message : "Activation failed.", ok: false });
    } finally {
      setBusy(false);
    }
  }

  async function disable() {
    setBusy(true);
    setMsg(null);
    try {
      await api.mfaDisable(code.trim());
      setEnabled(false);
      setCode("");
      setMsg({ text: "MFA disabled.", ok: true });
    } catch (e) {
      setMsg({ text: e instanceof ApiError ? e.message : "Disable failed.", ok: false });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card delay={0.1}>
      <CardHeader>
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-4 w-4 text-emerald-300" />
          <CardTitle>Multi-factor authentication</CardTitle>
        </div>
        <span
          className={
            enabled
              ? "rounded-full bg-emerald-400/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300 ring-1 ring-inset ring-emerald-400/20"
              : "rounded-full bg-white/5 px-2.5 py-1 text-[11px] font-medium text-muted-foreground ring-1 ring-inset ring-white/10"
          }
        >
          {enabled == null ? "…" : enabled ? "Enabled" : "Disabled"}
        </span>
      </CardHeader>

      <p className="text-xs text-muted-foreground">
        A TOTP second factor (Google Authenticator, 1Password, …) protects login
        and every approval/kill-switch decision (H-21).
      </p>

      {/* Enrolment */}
      {enabled === false && !secret && (
        <Button variant="primary" size="sm" className="mt-4" onClick={beginSetup} disabled={busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
          Enable MFA
        </Button>
      )}

      {secret && (
        <div className="mt-4 space-y-3">
          <div className="rounded-xl bg-white/[0.03] p-3 ring-1 ring-inset ring-white/[0.06]">
            <div className="mb-1 text-[11px] uppercase tracking-wider text-muted-foreground">
              Add this secret to your authenticator
            </div>
            <div className="flex items-center gap-2">
              <code className="min-w-0 flex-1 break-all font-mono text-sm text-foreground">
                {secret}
              </code>
              <button
                onClick={() => {
                  navigator.clipboard?.writeText(secret);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                }}
                className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-muted-foreground hover:bg-white/5 hover:text-foreground"
                aria-label="Copy secret"
              >
                {copied ? <Check className="h-4 w-4 text-emerald-300" /> : <Copy className="h-4 w-4" />}
              </button>
            </div>
            {uri && (
              <div className="mt-1 break-all font-mono text-[10px] text-muted-foreground/60">
                {uri}
              </div>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Input
              inputMode="numeric"
              maxLength={6}
              placeholder="6-digit code"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="w-40"
            />
            <Button variant="success" size="sm" onClick={activate} disabled={busy || code.length < 6}>
              Confirm & enable
            </Button>
          </div>
        </div>
      )}

      {/* Disable */}
      {enabled === true && (
        <div className="mt-4 flex items-center gap-2">
          <Input
            inputMode="numeric"
            maxLength={6}
            placeholder="Current code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="w-40"
          />
          <Button variant="secondary" size="sm" onClick={disable} disabled={busy || code.length < 6}>
            Disable MFA
          </Button>
        </div>
      )}

      {msg && (
        <p className={`mt-3 text-xs ${msg.ok ? "text-emerald-300" : "text-rose-300"}`}>{msg.text}</p>
      )}
    </Card>
  );
}
