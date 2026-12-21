import type { ReactNode } from "react";

interface CardProps {
  title?: string;
  eyebrow?: string;
  /** Optional link or control shown at the top right, e.g. "See all →". */
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Card({ title, eyebrow, action, children, className = "" }: CardProps) {
  return (
    <section
      className={`min-w-0 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 md:p-6 ${className}`}
    >
      {(eyebrow || title || action) && (
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            {eyebrow && <p className="eyebrow mb-1">{eyebrow}</p>}
            {title && <h2 className="font-display text-xl font-medium">{title}</h2>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
