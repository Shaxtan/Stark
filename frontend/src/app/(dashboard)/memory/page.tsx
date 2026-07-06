// Knowledge Explorer — browse the shared memory fabric live (Phase 8, Part 5).
// Episodic timeline, semantic facts (search + provenance + confidence),
// procedural playbooks, and the knowledge graph — all from /knowledge/* + the
// knowledge-graph endpoint. Replaces the previous demo layer.
import { PageHeading } from "@/components/ui/section-heading";
import { KnowledgeExplorer } from "@/components/knowledge/explorer";

export default function MemoryPage() {
  return (
    <>
      <PageHeading
        title="Knowledge Explorer"
        subtitle="The shared memory fabric — browse episodic events, semantic facts, procedural playbooks, and the knowledge graph, with provenance and confidence."
      />
      <KnowledgeExplorer />
    </>
  );
}
