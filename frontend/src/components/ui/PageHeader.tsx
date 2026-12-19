import type { ReactNode, Ref } from "react";

interface PageHeaderProps {
  title: ReactNode;
  eyebrow?: ReactNode;
  description?: ReactNode;
  /** Buttons or links shown beside the title on wide screens. */
  actions?: ReactNode;
  /** Lets a page move focus to its title after navigation. */
  titleRef?: Ref<HTMLHeadingElement>;
}

/** The top of every page: one <h1>, an optional eyebrow and description. */
export function PageHeader({ title, eyebrow, description, actions, titleRef }: PageHeaderProps) {
  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
        <h1
          ref={titleRef}
          tabIndex={titleRef ? -1 : undefined}
          className="font-display text-3xl font-medium leading-tight md:text-4xl break-words"
        >
          {title}
        </h1>
        {description && <p className="mt-2 text-[var(--color-muted)]">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </header>
  );
}
