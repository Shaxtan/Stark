"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { Sparkles, ChevronLeft, X } from "lucide-react";
import { NAV_GROUPS } from "@/lib/nav";
import { cn } from "@/lib/utils";

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

export function Sidebar({
  collapsed,
  mobileOpen,
  onClose,
  onToggleCollapse,
}: {
  collapsed: boolean;
  mobileOpen: boolean;
  onClose: () => void;
  onToggleCollapse: () => void;
}) {
  const pathname = usePathname();

  const panel = (
    <div className="flex h-full flex-col">
      {/* Logo + workspace */}
      <div className="flex items-center gap-3 px-2 pb-5 pt-1">
        <div className="relative grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-blue-500 to-cyan-400 shadow-[0_8px_24px_-8px_rgba(56,160,255,0.8)]">
          <Sparkles className="h-5 w-5 text-white" strokeWidth={2} />
        </div>
        {!collapsed && (
          <div className="min-w-0">
            <div className="truncate text-sm font-bold tracking-tight text-foreground">
              STARK
            </div>
            <div className="truncate text-[11px] text-muted-foreground">
              Control Plane
            </div>
          </div>
        )}
        <button
          onClick={onClose}
          className="ml-auto grid h-8 w-8 place-items-center rounded-lg text-muted-foreground hover:bg-white/5 lg:hidden"
          aria-label="Close menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Nav groups */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-1 pb-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            {!collapsed && (
              <div className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground/60">
                {group.title}
              </div>
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const active = isActive(pathname, item.href);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onClose}
                    title={collapsed ? item.label : undefined}
                    className={cn(
                      "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors",
                      collapsed && "justify-center",
                      active
                        ? "text-white"
                        : "text-muted-foreground hover:bg-white/5 hover:text-foreground",
                    )}
                  >
                    {active && (
                      <motion.span
                        layoutId="nav-active"
                        className="absolute inset-0 rounded-xl bg-gradient-to-r from-blue-500/20 to-cyan-400/10 ring-1 ring-inset ring-blue-400/30 shadow-[0_0_24px_-6px_rgba(56,160,255,0.6)]"
                        transition={{ type: "spring", stiffness: 380, damping: 32 }}
                      />
                    )}
                    <Icon
                      className={cn(
                        "relative z-10 h-[18px] w-[18px] shrink-0 transition-colors",
                        active ? "text-cyan-300" : "text-current",
                      )}
                      strokeWidth={1.75}
                    />
                    {!collapsed && (
                      <span className="relative z-10 truncate font-medium">
                        {item.label}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Footer: collapse toggle + system pill */}
      <div className="space-y-2 px-1 pt-2">
        {!collapsed && (
          <div className="flex items-center gap-2 rounded-xl bg-white/[0.03] px-3 py-2.5 ring-1 ring-inset ring-white/[0.06]">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
            </span>
            <span className="text-[11px] font-medium text-emerald-300">
              All systems operational
            </span>
          </div>
        )}
        <button
          onClick={onToggleCollapse}
          className="hidden w-full items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs text-muted-foreground hover:bg-white/5 hover:text-foreground lg:flex"
        >
          <ChevronLeft
            className={cn("h-4 w-4 transition-transform", collapsed && "rotate-180")}
          />
          {!collapsed && "Collapse"}
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop — floating rounded glass rail */}
      <aside
        className={cn(
          "fixed bottom-3 left-3 top-3 z-40 hidden rounded-[22px] glass-strong p-3 shadow-card transition-[width] duration-300 lg:block",
          collapsed ? "w-[76px]" : "w-[244px]",
        )}
      >
        {panel}
      </aside>

      {/* Mobile — drawer + overlay */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={onClose}
              className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden"
            />
            <motion.aside
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", stiffness: 320, damping: 34 }}
              className="fixed bottom-3 left-3 top-3 z-50 w-[260px] rounded-[22px] glass-strong p-3 shadow-card lg:hidden"
            >
              {panel}
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  );
}
