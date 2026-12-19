import type { ReactNode } from "react";

export type BadgeTone = "signal" | "danger" | "muted" | "primary" | "warning";

interface BadgeProps {
  tone?: BadgeTone;
  children: ReactNode;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  signal: "bg-[var(--color-signal-soft)] text-[var(--color-signal)]",
  danger: "bg-[var(--color-danger-soft)] text-[var(--color-danger)]",
  muted: "bg-[var(--color-canvas)] text-[var(--color-muted)]",
  primary: "bg-[var(--color-primary-soft)] text-[var(--color-primary)]",
  warning: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]",
};

export function Badge({ tone = "muted", children }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}
