// Map agent-platform statuses onto the design system's StatusKey set so the
// existing StatusPill renders them without changing the design language.
import type { StatusKey } from "@/lib/demo-data";

/** agents.status: idle | running | degraded | offline */
export function agentStatusKey(status: string): StatusKey {
  switch (status) {
    case "running":
      return "busy";
    case "idle":
      return "operational";
    case "degraded":
      return "paused";
    default:
      return "offline";
  }
}

/** agent_runs.status: running | success | error | timeout */
export function runStatusKey(status: string): StatusKey {
  switch (status) {
    case "running":
      return "busy";
    case "success":
      return "operational";
    case "error":
    case "timeout":
      return "error";
    default:
      return "offline";
  }
}

/** tasks.status: queued | dispatched | running | blocked | done | failed | cancelled */
export function taskStatusKey(status: string): StatusKey {
  switch (status) {
    case "running":
    case "dispatched":
      return "busy";
    case "done":
      return "operational";
    case "queued":
    case "blocked":
      return "paused";
    case "failed":
      return "error";
    default:
      return "offline";
  }
}
