"use client";

import { useEffect, useState } from "react";
import { Menu, Search, Bell, ShieldCheck, LogOut } from "lucide-react";
import { StatusPill } from "@/components/ui/status-pill";
import { useAuth } from "@/lib/use-auth";
import { cn } from "@/lib/utils";

function initials(name: string | null, email: string): string {
  if (name?.trim()) {
    const parts = name.trim().split(/\s+/);
    return (parts[0][0] + (parts[1]?.[0] ?? "")).toUpperCase();
  }
  return email.slice(0, 2).toUpperCase();
}

function Clock() {
  const [now, setNow] = useState<string>("");
  useEffect(() => {
    const fmt = () =>
      new Date().toLocaleTimeString("en-US", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      });
    setNow(fmt());
    const id = setInterval(() => setNow(fmt()), 1000);
    return () => clearInterval(id);
  }, []);
  // Render nothing until mounted to avoid hydration mismatch.
  return (
    <span className="tabular hidden text-sm font-medium text-foreground/80 sm:inline">
      {now || "--:--:--"}
    </span>
  );
}

export function Header({ onMenu }: { onMenu: () => void }) {
  const { user, logout } = useAuth();
  return (
    <header className="sticky top-0 z-30 px-4 pt-4 sm:px-6 lg:px-8">
      <div className="flex h-14 items-center gap-3 rounded-[18px] glass px-3 shadow-card sm:px-4">
        {/* Mobile menu */}
        <button
          onClick={onMenu}
          className="grid h-9 w-9 place-items-center rounded-lg text-muted-foreground hover:bg-white/5 hover:text-foreground lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Workspace + environment */}
        <div className="flex items-center gap-2.5">
          <div className="hidden flex-col leading-tight sm:flex">
            <span className="text-sm font-semibold text-foreground">
              STARK Workspace
            </span>
            <span className="text-[11px] text-muted-foreground">
              Personal AI OS
            </span>
          </div>
          <span className="rounded-md bg-white/5 px-2 py-1 text-[11px] font-medium text-muted-foreground ring-1 ring-inset ring-white/10">
            Local · Dev
          </span>
        </div>

        {/* Search */}
        <div className="ml-auto hidden items-center gap-2 rounded-xl bg-white/[0.04] px-3 py-2 text-sm text-muted-foreground ring-1 ring-inset ring-white/[0.06] md:flex md:w-64 lg:w-72">
          <Search className="h-4 w-4" />
          <input
            placeholder="Search agents, tasks, knowledge…"
            className="w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground/70 focus:outline-none"
          />
          <kbd className="rounded bg-white/5 px-1.5 py-0.5 text-[10px] text-muted-foreground/70 ring-1 ring-inset ring-white/10">
            ⌘K
          </kbd>
        </div>

        {/* Right cluster */}
        <div className="ml-auto flex items-center gap-2 md:ml-0">
          <span className="hidden items-center gap-1.5 rounded-full bg-blue-400/10 px-2.5 py-1 text-[11px] font-medium text-blue-300 ring-1 ring-inset ring-blue-400/20 lg:inline-flex">
            <ShieldCheck className="h-3.5 w-3.5" />2 agents active
          </span>
          <StatusPill status="operational" label="Healthy" pulse className="hidden sm:inline-flex" />
          <Clock />

          <button
            className="relative grid h-9 w-9 place-items-center rounded-lg text-muted-foreground hover:bg-white/5 hover:text-foreground"
            aria-label="Notifications"
          >
            <Bell className="h-[18px] w-[18px]" />
            <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-rose-400 ring-2 ring-[#0b1220]" />
          </button>

          <div className="flex items-center gap-2 rounded-full bg-white/[0.04] py-1 pl-1 pr-1.5 ring-1 ring-inset ring-white/[0.06]">
            <span
              className={cn(
                "grid h-7 w-7 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-blue-500 text-[11px] font-bold text-white",
                "shadow-[0_4px_14px_-4px_rgba(139,92,246,0.7)]",
              )}
              title={user ? `${user.email} · ${user.role}` : "Account"}
            >
              {user ? initials(user.name, user.email) : "··"}
            </span>
            <button
              onClick={logout}
              className="grid h-7 w-7 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-white/5 hover:text-rose-300"
              aria-label="Sign out"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
