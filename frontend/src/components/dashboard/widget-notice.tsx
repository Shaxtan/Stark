import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Centered icon + message used for the loading-failed / empty states every
 * dashboard widget needs. Centralizes the markup the widgets would otherwise
 * each re-implement; callers pass `className` to control height/padding so the
 * notice can fill a list, a chart area, or a graph canvas.
 */
export function WidgetNotice({
  icon: Icon,
  tone = "muted",
  className,
  children,
}: {
  icon: LucideIcon;
  tone?: "muted" | "error";
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2 py-10 text-center text-xs text-muted-foreground",
        className,
      )}
    >
      <Icon className={cn("h-5 w-5", tone === "error" ? "text-rose-300" : "opacity-60")} />
      {children}
    </div>
  );
}
