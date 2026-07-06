"use client";

import * as React from "react";
import { motion, type HTMLMotionProps } from "framer-motion";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl font-medium tracking-tight transition-[background,box-shadow,border-color,color] duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-50 select-none",
  {
    variants: {
      variant: {
        // Primary — electric blue → cyan gradient with soft glow.
        primary:
          "bg-gradient-to-r from-blue-500 to-cyan-400 text-white shadow-[0_8px_24px_-8px_rgba(56,160,255,0.7)] hover:shadow-[0_10px_30px_-6px_rgba(34,211,238,0.8)] hover:brightness-110",
        // Secondary — outlined glass.
        secondary:
          "glass text-foreground/90 hover:border-white/20 hover:bg-white/[0.07]",
        ghost:
          "text-muted-foreground hover:bg-white/5 hover:text-foreground",
        danger:
          "bg-gradient-to-r from-rose-500 to-red-500 text-white shadow-[0_8px_24px_-8px_rgba(244,63,94,0.7)] hover:brightness-110",
        success:
          "bg-gradient-to-r from-emerald-500 to-teal-400 text-white shadow-[0_8px_24px_-8px_rgba(52,211,153,0.7)] hover:brightness-110",
      },
      size: {
        sm: "h-8 px-3 text-xs",
        md: "h-10 px-4 text-sm",
        lg: "h-11 px-6 text-[15px]",
        icon: "h-9 w-9",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps
  extends HTMLMotionProps<"button">,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, children, ...props }, ref) => (
    <motion.button
      ref={ref}
      whileTap={{ scale: 0.97 }}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    >
      {children}
    </motion.button>
  ),
);
Button.displayName = "Button";

export { buttonVariants };
