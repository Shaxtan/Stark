// Unified Timeline — one chronological stream of everything the system did
// (Phase 8, Part 6), sourced entirely from the persisted event bus.
import { PageHeading } from "@/components/ui/section-heading";
import { UnifiedTimelineView } from "@/components/timeline/unified-timeline";

export default function TimelinePage() {
  return (
    <>
      <PageHeading
        title="Timeline"
        subtitle="Every CEO decision, delegation, ingestion, action, reflection, and approval — one chronological stream from the event bus."
      />
      <UnifiedTimelineView />
    </>
  );
}
