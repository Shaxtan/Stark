"use client";

import { motion } from "framer-motion";
import {
  Sunrise,
  Sparkles,
  Target,
  ShieldCheck,
  Briefcase,
  TrendingUp,
  AlertTriangle,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const STAT_ICON = {
  goals: Target,
  progress: TrendingUp,
  approvals: ShieldCheck,
  opportunities: Briefcase,
} as const;

/**
 * Morning Brief — the executive centerpiece. A live daily briefing aggregated
 * from GET /dashboard/brief (goals, opportunities, approvals, news, reflections,
 * schedules). Carries the greeting/headline, the brief bullets, the CEO's most
 * recent recommendations, and the four headline counts.
 */
export function MorningBrief() {
  const { data, error } = useApiResource(() => api.dashboardBrief());

  const stats = data
    ? [
        { key: "goals" as const, label: "Active goals", value: `${data.goals_active}` },
        {
          key: "progress" as const,
          label: "Avg progress",
          value: `${data.goals_avg_progress}%`,
        },
        {
          key: "approvals" as const,
          label: "Pending approvals",
          value: `${data.approvals_pending}`,
        },
        {
          key: "opportunities" as const,
          label: "Open roles",
          value: `${data.opportunities_open}`,
        },
      ]
    : [];

  return (
    <Card hover={false} glow="blue" className="relative overflow-hidden p-0">
      {/* Ambient sunrise wash */}
      <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-gradient-to-br from-amber-400/15 via-blue-500/10 to-transparent blur-2xl" />

      <div className="relative p-5 sm:p-6">
        <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-amber-300/90">
          <Sunrise className="h-4 w-4" />
          {data ? data.greeting : "Executive brief"}
        </div>

        {error ? (
          <WidgetNotice icon={AlertTriangle} tone="error" className="py-8">
            Couldn’t load your brief.
          </WidgetNotice>
        ) : !data ? (
          <div className="mt-3 space-y-3">
            <div className="h-7 w-2/3 animate-pulse rounded bg-white/[0.06]" />
            <div className="h-4 w-1/2 animate-pulse rounded bg-white/[0.04]" />
            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="h-16 animate-pulse rounded-xl bg-white/[0.04]" />
              ))}
            </div>
          </div>
        ) : (
          <>
            <h2 className="mt-2 max-w-3xl text-xl font-bold leading-snug tracking-tight text-gradient sm:text-2xl">
              {data.headline}
            </h2>

            {/* Brief bullets */}
            <ul className="mt-4 grid gap-2 sm:grid-cols-2">
              {data.summary_points.map((p, i) => (
                <motion.li
                  key={i}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.05 * i, duration: 0.35 }}
                  className="flex items-start gap-2 text-sm text-foreground/85"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-blue-400 shadow-[0_0_8px_1px_rgba(59,130,246,0.6)]" />
                  {p}
                </motion.li>
              ))}
            </ul>

            {/* Stat chips */}
            <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {stats.map((s, i) => {
                const Icon = STAT_ICON[s.key];
                return (
                  <motion.div
                    key={s.key}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.1 + 0.05 * i, duration: 0.35 }}
                    className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3"
                  >
                    <Icon className="h-4 w-4 text-blue-300" strokeWidth={1.75} />
                    <div className="tabular mt-2 text-xl font-bold text-foreground">
                      {s.value}
                    </div>
                    <div className="text-[11px] text-muted-foreground">{s.label}</div>
                  </motion.div>
                );
              })}
            </div>

            {/* CEO recommendations */}
            {data.recommendations.length > 0 && (
              <div className="mt-5 rounded-xl border border-violet-400/15 bg-violet-400/[0.04] p-4">
                <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-violet-300">
                  <Sparkles className="h-3.5 w-3.5" />
                  CEO recommendations
                </div>
                <ul className="mt-2 space-y-1.5">
                  {data.recommendations.map((r, i) => (
                    <li key={i} className="text-sm text-foreground/80">
                      · {r}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
