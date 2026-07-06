"use client";

import * as React from "react";
import { motion, type HTMLMotionProps } from "framer-motion";
import { cn } from "@/lib/utils";

type Glow = "none" | "blue" | "violet" | "emerald";

const GLOW: Record<Glow, string> = {
  none: "",
  blue: "hover:shadow-glow",
  violet: "hover:shadow-glow-violet",
  emerald: "hover:shadow-glow-emerald",
};

export interface CardProps extends HTMLMotionProps<"div"> {
  /** Lift + brighten on hover. */
  hover?: boolean;
  /** Stagger entrance for grids. */
  delay?: number;
  /** Accent glow color on hover. */
  glow?: Glow;
}

/**
 * GlassCard — the core surface of the design system.
 * Rounded 20px, thin border, glass blur, soft shadow, hover elevation,
 * subtle top hairline so it never reads as flat.
 */
export const Card = React.forwardRef<HTMLDivElement, CardProps>(
  (
    { className, hover = true, delay = 0, glow = "none", children, ...props },
    ref,
  ) => (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, delay, ease: [0.22, 1, 0.36, 1] }}
      whileHover={hover ? { y: -4 } : undefined}
      className={cn(
        "hairline-top relative overflow-hidden rounded-[20px] glass p-5 shadow-card transition-[box-shadow,border-color,transform] duration-300",
        hover && "hover:border-white/15",
        GLOW[glow],
        className,
      )}
      {...props}
    >
      {children}
    </motion.div>
  ),
);
Card.displayName = "Card";

export function CardHeader({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("mb-4 flex items-start justify-between gap-3", className)}
      {...props}
    />
  );
}

export function CardTitle({
  className,
  ...props
}: React.HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h3
      className={cn(
        "text-sm font-semibold tracking-tight text-foreground/90",
        className,
      )}
      {...props}
    />
  );
}

export function CardDescription({
  className,
  ...props
}: React.HTMLAttributes<HTMLParagraphElement>) {
  return (
    <p className={cn("text-xs text-muted-foreground", className)} {...props} />
  );
}

export function CardContent({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("", className)} {...props} />;
}
