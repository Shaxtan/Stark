// Goals — first-class long-term objectives the CEO plans against (Phase 8, Part 2).
// Live CRUD over GET/POST/PATCH /goals with milestones, success criteria,
// progress, links, and the decomposed task graph.
import { PageHeading } from "@/components/ui/section-heading";
import { GoalsWorkspace } from "@/components/goals/goals-workspace";

export default function GoalsPage() {
  return (
    <>
      <PageHeading
        title="Goals"
        subtitle="Your long-term objectives — first-class objects the CEO plans, delegates, and reports progress against."
      />
      <GoalsWorkspace />
    </>
  );
}
