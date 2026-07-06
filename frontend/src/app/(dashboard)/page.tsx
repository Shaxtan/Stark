// Executive Workspace — the redesigned mission-control home (Phase 8, Part 1).
// Every widget is live from the control plane (GET /dashboard/*, /goals,
// /opportunities, /knowledge, /metrics); each owns its own fetch and renders
// its own loading / empty / error state. No demo data.
import Link from "next/link";
import { Crown, Plus } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Button } from "@/components/ui/button";
import { HeroStatus } from "@/components/dashboard/hero-status";
import { KillSwitch } from "@/components/system/kill-switch";
import { MorningBrief } from "@/components/dashboard/morning-brief";
import { TodayPriorities } from "@/components/dashboard/today-priorities";
import { ActiveSchedules } from "@/components/dashboard/active-schedules";
import { SummaryMetrics } from "@/components/dashboard/summary-metrics";
import { ActiveGoals } from "@/components/dashboard/active-goals";
import { AgentActivityChart } from "@/components/dashboard/agent-activity-chart";
import { PendingApprovals } from "@/components/dashboard/pending-approvals";
import { CareerHighlights } from "@/components/dashboard/career-highlights";
import { LatestNews } from "@/components/dashboard/latest-news";
import { KnowledgeGrowth } from "@/components/dashboard/knowledge-growth";
import { CostSummary } from "@/components/dashboard/cost-summary";
import { ActivityFeed } from "@/components/dashboard/activity-feed";

export default function DashboardPage() {
  return (
    <>
      <PageHeading
        title="Executive Workspace"
        subtitle="Your AI operating system at a glance — the morning brief, today’s priorities, goals, and everything the agents are doing for you."
        actions={
          <>
            <Link href="/ceo">
              <Button variant="secondary" size="md">
                <Crown className="h-4 w-4" />
                Ask the CEO
              </Button>
            </Link>
            <Link href="/goals">
              <Button variant="primary" size="md">
                <Plus className="h-4 w-4" />
                New goal
              </Button>
            </Link>
          </>
        }
      />

      {/* Global kill switch status (H-21) */}
      <KillSwitch />

      {/* System Health */}
      <HeroStatus />

      {/* Morning Brief + CEO Recommendations */}
      <MorningBrief />

      {/* Today's Priorities + Active Schedules */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <TodayPriorities delay={0.05} className="lg:col-span-2" />
        <ActiveSchedules delay={0.1} />
      </div>

      {/* Headline metrics (knowledge / cost / memory / API counts) */}
      <SummaryMetrics />

      {/* Active Goals + Running Agent Activity */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <ActiveGoals delay={0.05} />
        <AgentActivityChart className="lg:col-span-2" />
      </div>

      {/* Approvals & external actions · Career · News */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <PendingApprovals delay={0.05} />
        <CareerHighlights delay={0.1} />
        <LatestNews delay={0.15} />
      </div>

      {/* Knowledge growth · Cost · Live activity feed */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <KnowledgeGrowth delay={0.05} />
        <CostSummary delay={0.1} />
        <ActivityFeed delay={0.15} />
      </div>
    </>
  );
}
