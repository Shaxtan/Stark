// Shared dashboard types — mirror the backend API contracts (MVP §12).
// Structure only.

export type AgentStatus = "idle" | "running" | "degraded" | "offline";
export type GoalStatus =
  | "open" | "planning" | "in_progress" | "done" | "failed" | "cancelled";
export type RiskLevel = "auto" | "approve" | "deny";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired";

export interface Agent {
  id: string;
  name: string;
  status: AgentStatus;
}

export interface Goal {
  id: string;
  title: string;
  status: GoalStatus;
}

export interface Approval {
  id: string;
  agent: string;
  action_type: string;
  action_payload: Record<string, unknown>;
  risk: RiskLevel;
  status: ApprovalStatus;
  rationale: string;
  expires_at: string;
}
