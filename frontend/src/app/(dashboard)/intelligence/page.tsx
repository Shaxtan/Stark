// Intelligence Dashboard — live system intelligence metrics (Phase 8, Part 8):
// memory growth, orchestration, execution stats, token/cost usage, and per-agent
// performance, all from GET /metrics/intelligence.
import { PageHeading } from "@/components/ui/section-heading";
import { IntelligenceDashboard } from "@/components/intelligence/intelligence-dashboard";

export default function IntelligencePage() {
  return (
    <>
      <PageHeading
        title="Intelligence"
        subtitle="How the system is learning and performing — memories, reflections, knowledge growth, orchestration, execution, and per-agent performance, live."
      />
      <IntelligenceDashboard />
    </>
  );
}
