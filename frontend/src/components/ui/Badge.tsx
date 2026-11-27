import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

interface BadgeProps {
  children: ReactNode;
  variant?: "neutral" | "accent" | "success" | "warning" | "danger";
  className?: string;
}

export function Badge({ children, variant = "neutral", className }: BadgeProps) {
  const styles = {
    neutral: "bg-[var(--bg-secondary)] text-[var(--text-secondary)] border-[var(--border-subtle)]",
    accent: "bg-[var(--accent-soft)] text-[var(--accent-text)] border-transparent",
    success: "bg-emerald-500/10 text-[var(--success)] border-transparent",
    warning: "bg-amber-500/10 text-[var(--warning)] border-transparent",
    danger: "bg-red-500/10 text-[var(--danger)] border-transparent",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium leading-4",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("animate-pulse rounded-md bg-[var(--bg-hover)]", className)}
      aria-hidden="true"
    />
  );
}
