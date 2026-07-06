"use client";

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, History, Loader2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type UnifiedEvent } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const ACCENT: Record<string, string> = {
  rose: "bg-rose-400 shadow-[0_0_10px_1px_rgba(251,113,133,0.5)]",
  violet: "bg-violet-400 shadow-[0_0_10px_1px_rgba(139,92,246,0.5)]",
  cyan: "bg-cyan-400 shadow-[0_0_10px_1px_rgba(34,211,238,0.5)]",
  emerald: "bg-emerald-400 shadow-[0_0_10px_1px_rgba(52,211,153,0.5)]",
  amber: "bg-amber-400 shadow-[0_0_10px_1px_rgba(251,191,36,0.5)]",
  blue: "bg-blue-400 shadow-[0_0_10px_1px_rgba(59,130,246,0.5)]",
  slate: "bg-slate-500",
};

const PAGE = 40;

function dayLabel(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const yst = new Date(today);
  yst.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === yst.toDateString()) return "Yesterday";
  return d.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" });
}

function timeLabel(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

export function UnifiedTimelineView() {
  const [category, setCategory] = useState<string | null>(null);
  const [events, setEvents] = useState<UnifiedEvent[] | null>(null);
  const [categories, setCategories] = useState<string[]>([]);
  const [error, setError] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [done, setDone] = useState(false);

  const load = useCallback(
    async (before?: string) => {
      try {
        const res = await api.unifiedTimeline({
          limit: PAGE,
          before,
          category: category ?? undefined,
        });
        setCategories(res.categories);
        setEvents((prev) => (before && prev ? [...prev, ...res.events] : res.events));
        setDone(res.events.length < PAGE);
      } catch {
        setError(true);
      }
    },
    [category],
  );

  useEffect(() => {
    setEvents(null);
    setDone(false);
    setError(false);
    load();
  }, [load]);

  async function loadMore() {
    if (!events?.length) return;
    setLoadingMore(true);
    await load(events[events.length - 1].created_at);
    setLoadingMore(false);
  }

  let lastDay = "";

  return (
    <div className="space-y-4">
      {/* Category filter */}
      <div className="flex flex-wrap gap-1.5">
        <Chip active={category === null} onClick={() => setCategory(null)} label="All" />
        {categories.map((c) => (
          <Chip key={c} active={category === c} onClick={() => setCategory(c)} label={c} />
        ))}
      </div>

      <Card hover={false}>
        {error ? (
          <WidgetNotice icon={AlertTriangle} tone="error">
            Couldn’t load the timeline.
          </WidgetNotice>
        ) : !events ? (
          <div className="space-y-2">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="h-12 animate-pulse rounded-lg bg-white/[0.04]" />
            ))}
          </div>
        ) : events.length === 0 ? (
          <WidgetNotice icon={History}>
            Nothing on the bus yet{category ? ` in “${category}”` : ""}.
          </WidgetNotice>
        ) : (
          <div className="relative">
            <span className="absolute left-[7px] top-2 h-[calc(100%-1rem)] w-px bg-gradient-to-b from-white/12 to-transparent" />
            <div className="space-y-1">
              {events.map((e, i) => {
                const day = dayLabel(e.created_at);
                const showDay = day !== lastDay;
                lastDay = day;
                return (
                  <div key={e.id}>
                    {showDay && (
                      <div className="mb-1 mt-3 pl-6 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground first:mt-0">
                        {day}
                      </div>
                    )}
                    <motion.div
                      initial={{ opacity: 0, x: -6 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: Math.min(i * 0.015, 0.3), duration: 0.3 }}
                      className="relative flex items-start gap-3 rounded-lg px-2 py-2 pl-6 transition-colors hover:bg-white/[0.02]"
                    >
                      <span
                        className={cn(
                          "absolute left-[3px] top-3.5 h-2 w-2 rounded-full",
                          ACCENT[e.accent] ?? ACCENT.slate,
                        )}
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-sm font-medium text-foreground">
                            {e.title}
                          </span>
                          <span className="shrink-0 rounded bg-white/5 px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                            {e.category}
                          </span>
                        </div>
                        <p className="truncate text-xs text-muted-foreground">{e.detail}</p>
                      </div>
                      <span className="tabular shrink-0 text-[11px] text-muted-foreground">
                        {timeLabel(e.created_at)}
                      </span>
                    </motion.div>
                  </div>
                );
              })}
            </div>

            {!done && (
              <div className="mt-4 flex justify-center">
                <Button variant="secondary" size="sm" onClick={loadMore} disabled={loadingMore}>
                  {loadingMore && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Load more
                </Button>
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}

function Chip({ active, onClick, label }: { active: boolean; onClick: () => void; label: string }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "rounded-full px-3 py-1.5 text-xs font-medium capitalize transition-colors",
        active
          ? "bg-white/10 text-foreground ring-1 ring-inset ring-white/15"
          : "text-muted-foreground hover:bg-white/5 hover:text-foreground",
      )}
    >
      {label}
    </button>
  );
}
