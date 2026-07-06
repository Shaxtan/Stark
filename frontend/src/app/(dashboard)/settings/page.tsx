// Settings — workspace, model, and safety configuration. New premium screen.
"use client";

import { useState } from "react";
import { User, Cpu, ShieldCheck, Bell, Power } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { MfaCard } from "@/components/system/mfa-card";
import { KillSwitch } from "@/components/system/kill-switch";
import { cn } from "@/lib/utils";

function Toggle({ defaultOn = false }: { defaultOn?: boolean }) {
  const [on, setOn] = useState(defaultOn);
  return (
    <button
      onClick={() => setOn((v) => !v)}
      className={cn(
        "relative h-6 w-11 rounded-full ring-1 ring-inset transition-colors",
        on ? "bg-blue-500/80 ring-blue-400/40" : "bg-white/10 ring-white/10",
      )}
      aria-pressed={on}
    >
      <span
        className={cn(
          "absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform",
          on ? "translate-x-[22px]" : "translate-x-0.5",
        )}
      />
    </button>
  );
}

function Row({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-4 py-3.5">
      <div>
        <div className="text-sm font-medium text-foreground">{label}</div>
        {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
      </div>
      {children}
    </div>
  );
}

export default function SettingsPage() {
  return (
    <>
      <PageHeading
        title="Settings"
        subtitle="Workspace identity, model tier, and the safety controls that govern your agents."
        actions={
          <Button variant="primary" size="md">
            Save changes
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card delay={0}>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <User className="h-4 w-4 text-blue-300" />
              <CardTitle>Workspace</CardTitle>
            </div>
          </CardHeader>
          <div className="divide-y divide-white/[0.05]">
            <Row label="Workspace name" hint="Shown in the header">
              <input
                defaultValue="STARK Workspace"
                className="w-44 rounded-lg bg-white/5 px-3 py-1.5 text-sm text-foreground ring-1 ring-inset ring-white/10 focus:outline-none focus:ring-blue-400/40"
              />
            </Row>
            <Row label="Environment" hint="Deployment target">
              <input
                defaultValue="Local · Dev"
                className="w-44 rounded-lg bg-white/5 px-3 py-1.5 text-sm text-foreground ring-1 ring-inset ring-white/10 focus:outline-none focus:ring-blue-400/40"
              />
            </Row>
          </div>
        </Card>

        <Card delay={0.05}>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <Cpu className="h-4 w-4 text-cyan-300" />
              <CardTitle>Model</CardTitle>
            </div>
          </CardHeader>
          <div className="divide-y divide-white/[0.05]">
            <Row label="Default model" hint="High-capability tier">
              <span className="rounded-lg bg-white/5 px-3 py-1.5 font-mono text-xs text-foreground ring-1 ring-inset ring-white/10">
                claude-opus-4-8
              </span>
            </Row>
            <Row label="Cheap model" hint="Cost-saving tier">
              <span className="rounded-lg bg-white/5 px-3 py-1.5 font-mono text-xs text-foreground ring-1 ring-inset ring-white/10">
                claude-haiku-4-5
              </span>
            </Row>
          </div>
        </Card>

        {/* Real MFA / TOTP enrolment (H-21) */}
        <MfaCard />

        {/* Real global kill switch (H-21) */}
        <Card delay={0.12}>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <Power className="h-4 w-4 text-rose-300" />
              <CardTitle>Kill switch</CardTitle>
            </div>
          </CardHeader>
          <p className="mb-3 text-xs text-muted-foreground">
            Immediately halt all agent execution, scheduled jobs, and external
            actions. MFA-gated and audited (H-21).
          </p>
          <KillSwitch />
        </Card>

        <Card delay={0.18}>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 text-emerald-300" />
              <CardTitle>Safety</CardTitle>
            </div>
          </CardHeader>
          <div className="divide-y divide-white/[0.05]">
            <Row label="Daily cost cap" hint="H-22 — hard limit">
              <Toggle defaultOn />
            </Row>
            <Row label="Auto-pause on error spike" hint="Degrade gracefully">
              <Toggle />
            </Row>
          </div>
        </Card>

        <Card delay={0.22}>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <Bell className="h-4 w-4 text-violet-300" />
              <CardTitle>Notifications</CardTitle>
            </div>
          </CardHeader>
          <div className="divide-y divide-white/[0.05]">
            <Row label="Approval requests" hint="Notify on new HITL items">
              <Toggle defaultOn />
            </Row>
            <Row label="Agent errors" hint="Notify on failures">
              <Toggle defaultOn />
            </Row>
            <Row label="Daily digest" hint="Morning summary email">
              <Toggle />
            </Row>
          </div>
        </Card>
      </div>
    </>
  );
}
