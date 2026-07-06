"use client";

// Career — the operator's career command center (Phase 4 M5).
// Composes: pipeline summary + Career Assistant (résumé / skill-gap via the
// Gemini-powered career agent) + Opportunities CRUD. Consumes only existing APIs.

import { useState } from "react";
import { Briefcase } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { CareerAssistant } from "@/components/career/career-assistant";
import { OpportunitiesPanel } from "@/components/career/opportunities-panel";
import { api, OPPORTUNITY_STATUSES, type Opportunity } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const STATUS_TONE: Record<string, "neutral" | "blue" | "violet" | "amber" | "emerald" | "rose"> = {
  discovered: "neutral", interested: "blue", applied: "violet",
  interviewing: "amber", offer: "emerald", rejected: "rose", closed: "neutral",
};

function PipelineSummary({ opps }: { opps: Opportunity[] | null }) {
  const total = opps?.length ?? 0;
  const counts = OPPORTUNITY_STATUSES.map((s) => ({
    status: s,
    n: opps ? opps.filter((o) => o.status === s).length : 0,
  })).filter((c) => c.n > 0);

  return (
    <Card hover={false} glow="blue">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs uppercase tracking-wide text-muted-foreground">Pipeline</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-gradient">{total}</span>
            <span className="text-sm text-muted-foreground">opportunities tracked</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {counts.length === 0 ? (
            <span className="text-xs text-muted-foreground">No opportunities yet.</span>
          ) : (
            counts.map((c) => (
              <Badge key={c.status} tone={STATUS_TONE[c.status] ?? "neutral"}>
                {c.n} {c.status}
              </Badge>
            ))
          )}
        </div>
      </div>
    </Card>
  );
}

export default function CareerPage() {
  const [nonce, setNonce] = useState(0);
  const { data: agents } = useApiResource(() => api.listAgents());
  const careerId = agents?.find((a) => a.name === "career")?.id ?? null;
  const { data: opps } = useApiResource(() => api.listOpportunities({ limit: 200 }), [nonce]);

  return (
    <div className="space-y-6">
      <PageHeading
        title="Career"
        subtitle="Résumé intelligence, skill-gap analysis, and your opportunity pipeline — grounded in your real profile."
        actions={
          <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:inline-flex">
            <Briefcase className="h-3.5 w-3.5" /> Career agent
          </span>
        }
      />

      <PipelineSummary opps={opps} />

      <div className="grid gap-4 lg:grid-cols-2">
        <CareerAssistant careerAgentId={careerId} />
        <OpportunitiesPanel onChange={() => setNonce((n) => n + 1)} />
      </div>
    </div>
  );
}
