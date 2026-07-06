"use client";

import { motion } from "framer-motion";
import { Activity, Cpu, DollarSign, Zap, ArrowRight } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatusPill } from "@/components/ui/status-pill";
import type { StatusKey } from "@/lib/demo-data";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

function formatUptime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

const LOADING = "—";

/** Hero card — overall AI system status with an animated radar pulse (live via /dashboard/hero). */
export function HeroStatus() {
  const { data } = useApiResource(() => api.dashboardHero());

  // StatusPill only knows the StatusKey set; map "degraded" onto its closest token.
  const pillStatus: StatusKey = data?.status === "operational" ? "operational" : "paused";
  const pillLabel = data?.status_label ?? "Checking status…";

  const facts = [
    {
      icon: Cpu,
      label: "Active agents",
      value: data ? `${data.active_agents} / ${data.total_agents}` : LOADING,
      accent: "text-blue-300",
    },
    {
      icon: Zap,
      label: "Tasks running",
      value: data ? `${data.running_tasks}` : LOADING,
      accent: "text-cyan-300",
    },
    {
      icon: DollarSign,
      label: "Cost today",
      value: data ? `$${data.cost_today.toFixed(2)}` : LOADING,
      accent: "text-emerald-300",
    },
    {
      icon: Activity,
      label: "Uptime",
      value: data ? formatUptime(data.uptime_seconds) : LOADING,
      accent: "text-violet-300",
    },
  ];

  return (
    <Card delay={0} hover={false} className="relative p-6 sm:p-8" glow="none">
      {/* ambient glows */}
      <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-blue-500/15 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 left-1/3 h-64 w-64 rounded-full bg-violet-500/10 blur-3xl" />

      <div className="relative flex flex-col gap-8 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-xl">
          <StatusPill status={pillStatus} label={pillLabel} pulse />
          <h2 className="mt-4 text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            Your AI operating system is{" "}
            <span className="text-gradient">running smoothly</span>
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            The control plane is healthy. Agents are planning, executing, and
            reflecting across the shared memory fabric in real time.
          </p>

          <div className="mt-6 flex flex-wrap items-center gap-2">
            <Button variant="primary" size="md">
              Open command center
              <ArrowRight className="h-4 w-4" />
            </Button>
            <Button variant="secondary" size="md">
              View activity
            </Button>
          </div>
        </div>

        {/* Animated radar */}
        <div className="relative grid h-44 w-44 shrink-0 place-items-center self-center">
          <div className="absolute inset-0 rounded-full border border-white/10" />
          <div className="absolute inset-6 rounded-full border border-white/10" />
          <div className="absolute inset-12 rounded-full border border-white/10" />
          <motion.div
            className="absolute inset-0 rounded-full"
            style={{
              background:
                "conic-gradient(from 0deg, rgba(56,160,255,0.35), transparent 35%)",
            }}
            animate={{ rotate: 360 }}
            transition={{ duration: 4, repeat: Infinity, ease: "linear" }}
          />
          <div className="absolute h-20 w-20 rounded-full bg-blue-500/20 blur-xl" />
          <div className="relative grid h-16 w-16 place-items-center rounded-full bg-gradient-to-br from-blue-500 to-cyan-400 shadow-[0_0_40px_-6px_rgba(56,160,255,0.9)]">
            <Cpu className="h-7 w-7 text-white" />
          </div>
        </div>
      </div>

      {/* Fact strip */}
      <div className="relative mt-8 grid grid-cols-2 gap-3 border-t border-white/[0.06] pt-6 sm:grid-cols-4">
        {facts.map((f) => (
          <div key={f.label} className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-white/5 ring-1 ring-inset ring-white/10">
              <f.icon className={`h-4 w-4 ${f.accent}`} strokeWidth={1.75} />
            </div>
            <div>
              <div className="tabular text-lg font-bold leading-none text-foreground">
                {f.value}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground">{f.label}</div>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
