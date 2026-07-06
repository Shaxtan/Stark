import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

// shadcn/ui class-name helper.
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Compact relative timestamp, e.g. "just now", "3m", "2h", "5d". Returns "" for
 * a missing/unparseable input. Future timestamps clamp to "just now".
 */
export function relativeTime(input: string | number | Date | null | undefined): string {
  if (input === null || input === undefined) return "";
  const then = new Date(input).getTime();
  if (Number.isNaN(then)) return "";
  const secs = Math.floor((Date.now() - then) / 1000);
  if (secs < 45) return "just now";
  if (secs < 3600) return `${Math.round(secs / 60)}m`;
  if (secs < 86400) return `${Math.round(secs / 3600)}h`;
  if (secs < 604800) return `${Math.round(secs / 86400)}d`;
  return `${Math.round(secs / 604800)}w`;
}
