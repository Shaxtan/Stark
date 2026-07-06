// ──────────────────────────────────────────────────────────────────────────
// Shared UI types.
//
// Every dashboard widget is now live from the control plane; the demo display
// arrays that formerly lived here have been removed (Phase 8). Only these two
// presentation types remain — they are consumed by the design-system primitives
// (StatusPill, MetricCard) and the widgets that map live API data onto them.
// ──────────────────────────────────────────────────────────────────────────

export type StatusKey =
  | "operational"
  | "busy"
  | "paused"
  | "error"
  | "offline";

export interface MetricStat {
  key: string;
  label: string;
  value: string;
  delta: number; // percent vs. yesterday
  icon: string;
  accent: "blue" | "cyan" | "emerald" | "violet" | "teal" | "amber";
}
