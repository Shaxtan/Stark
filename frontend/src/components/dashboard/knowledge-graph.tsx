"use client";

import { motion } from "framer-motion";
import { AlertTriangle, Network } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type KnowledgeGraphData, type GraphNode } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

// Force-graph palette — the design system owns the look; the backend owns the
// semantics (which subjects, how large, which co-occur).
const PALETTE = ["#3B82F6", "#22D3EE", "#8B5CF6", "#34D399", "#2DD4BF"];
const TAG_TONES = ["blue", "emerald", "violet", "amber"] as const;
const CORE = { x: 50, y: 50, r: 9, c: "#3B82F6" };
const RING_RADIUS = 34;

interface LaidOutNode extends GraphNode {
  x: number;
  y: number;
  r: number;
  c: string;
}

/** Lay subjects out evenly around the central memory hub; size by fact weight. */
function layout(nodes: GraphNode[]): LaidOutNode[] {
  const maxW = Math.max(...nodes.map((n) => n.weight), 1);
  return nodes.map((n, i) => {
    const angle = (i / nodes.length) * 2 * Math.PI - Math.PI / 2;
    const r = 4 + Math.round((n.weight / maxW) * 4); // 4–8 px by relative weight
    return {
      ...n,
      x: 50 + RING_RADIUS * Math.cos(angle),
      y: 50 + RING_RADIUS * Math.sin(angle),
      r,
      c: PALETTE[i % PALETTE.length],
    };
  });
}

function GraphBody({ data }: { data: KnowledgeGraphData }) {
  const nodes = layout(data.nodes);
  const byId = new Map(nodes.map((n) => [n.id, n]));

  return (
    <>
      <div className="relative flex-1">
        <svg viewBox="0 0 100 100" className="h-56 w-full">
          {/* Base spokes: hub → each subject */}
          {nodes.map((n) => (
            <motion.line
              key={`spoke-${n.id}`}
              x1={CORE.x}
              y1={CORE.y}
              x2={n.x}
              y2={n.y}
              stroke="rgba(148,163,184,0.22)"
              strokeWidth={0.4}
              initial={{ pathLength: 0, opacity: 0 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ delay: 0.3, duration: 0.8 }}
            />
          ))}

          {/* Co-occurrence edges: subjects sharing source episodes */}
          {data.edges.map((e) => {
            const a = byId.get(e.source);
            const b = byId.get(e.target);
            if (!a || !b) return null;
            return (
              <motion.line
                key={`edge-${e.source}-${e.target}`}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke="rgba(99,102,241,0.35)"
                strokeWidth={0.5}
                initial={{ pathLength: 0, opacity: 0 }}
                animate={{ pathLength: 1, opacity: 1 }}
                transition={{ delay: 0.5, duration: 0.8 }}
              />
            );
          })}

          {/* Central memory hub */}
          <motion.g
            initial={{ scale: 0, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ type: "spring", stiffness: 200 }}
            style={{ transformOrigin: `${CORE.x}px ${CORE.y}px` }}
          >
            <circle cx={CORE.x} cy={CORE.y} r={CORE.r + 2} fill={CORE.c} opacity={0.18}>
              <animate
                attributeName="r"
                values={`${CORE.r + 1};${CORE.r + 4};${CORE.r + 1}`}
                dur="3s"
                repeatCount="indefinite"
              />
            </circle>
            <circle cx={CORE.x} cy={CORE.y} r={CORE.r} fill={CORE.c} />
          </motion.g>

          {/* Subject nodes */}
          {nodes.map((n, i) => (
            <motion.g
              key={n.id}
              initial={{ scale: 0, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ delay: 0.1 * i, type: "spring", stiffness: 200 }}
              style={{ transformOrigin: `${n.x}px ${n.y}px` }}
            >
              <title>{`${n.label} · ${n.weight} facts`}</title>
              <circle cx={n.x} cy={n.y} r={n.r + 2} fill={n.c} opacity={0.18}>
                <animate
                  attributeName="r"
                  values={`${n.r + 1};${n.r + 4};${n.r + 1}`}
                  dur="3s"
                  repeatCount="indefinite"
                />
              </circle>
              <circle cx={n.x} cy={n.y} r={n.r} fill={n.c} />
            </motion.g>
          ))}
        </svg>
      </div>

      <div className="mt-2 flex flex-wrap gap-2">
        {data.categories.map((c, i) => (
          <Badge key={c.label} tone={TAG_TONES[i % TAG_TONES.length]}>
            {c.label}
          </Badge>
        ))}
      </div>
    </>
  );
}

/** Knowledge Graph — semantic memory fabric, live from GET /dashboard/knowledge-graph (Phase 2.5). */
export function KnowledgeGraph({ delay = 0 }: { delay?: number }) {
  const { data, error } = useApiResource(() => api.dashboardKnowledgeGraph());

  return (
    <Card delay={delay} className="flex h-full flex-col">
      <CardHeader>
        <div>
          <CardTitle>Knowledge Graph</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Semantic memory fabric
          </p>
        </div>
        {data && (
          <Badge tone="violet">{data.total_facts.toLocaleString()} facts</Badge>
        )}
      </CardHeader>

      {error ? (
        <WidgetNotice icon={AlertTriangle} tone="error" className="h-56 py-0">
          Couldn’t load the knowledge graph.
        </WidgetNotice>
      ) : !data ? (
        <div className="h-56 animate-pulse rounded-xl bg-white/[0.04]" />
      ) : data.nodes.length === 0 ? (
        <WidgetNotice icon={Network} className="h-56 py-0">
          No semantic memory yet — facts will appear as agents learn.
        </WidgetNotice>
      ) : (
        <GraphBody data={data} />
      )}
    </Card>
  );
}
