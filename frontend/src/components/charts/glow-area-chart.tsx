"use client";

import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";

type Datum = { value: number } & Record<string, string | number>;

const ACCENTS: Record<string, string> = {
  blue: "#3B82F6",
  cyan: "#22D3EE",
  emerald: "#34D399",
  violet: "#8B5CF6",
  teal: "#2DD4BF",
};

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="glass-strong rounded-xl px-3 py-2 text-xs shadow-card">
      <div className="mb-0.5 text-muted-foreground">{label}</div>
      <div className="tabular font-semibold text-foreground">
        {payload[0].value}
      </div>
    </div>
  );
}

/**
 * Modern area chart — gradient fill, soft glowing line, thin grid,
 * animated draw-in. Used for activity / cost / throughput.
 */
export function GlowAreaChart({
  data,
  xKey = "t",
  accent = "blue",
  height = 240,
  prefix = "",
}: {
  data: Datum[];
  xKey?: string;
  accent?: keyof typeof ACCENTS;
  height?: number;
  prefix?: string;
}) {
  const color = ACCENTS[accent];
  const id = `grad-${accent}`;

  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.45} />
            <stop offset="100%" stopColor={color} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid
          vertical={false}
          stroke="rgba(255,255,255,0.06)"
          strokeDasharray="3 6"
        />
        <XAxis
          dataKey={xKey}
          tickLine={false}
          axisLine={false}
          tick={{ fill: "rgba(148,163,184,0.7)", fontSize: 11 }}
          dy={8}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          tick={{ fill: "rgba(148,163,184,0.7)", fontSize: 11 }}
          width={48}
          tickFormatter={(v) => `${prefix}${v}`}
        />
        <Tooltip
          content={<ChartTooltip />}
          cursor={{ stroke: color, strokeOpacity: 0.3, strokeWidth: 1 }}
        />
        <Area
          type="monotone"
          dataKey="value"
          stroke={color}
          strokeWidth={2.5}
          fill={`url(#${id})`}
          dot={false}
          activeDot={{ r: 4, fill: color, stroke: "white", strokeWidth: 1 }}
          animationDuration={900}
          style={{ filter: `drop-shadow(0 6px 14px ${color}55)` }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
