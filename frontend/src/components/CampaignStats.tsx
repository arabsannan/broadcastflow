import type { CampaignStatus } from "../types";
import { summarise } from "../lib/campaignStats";

export function CampaignStats({ campaigns }: { campaigns: CampaignStatus[] }) {
  return (
    <dl className="grid grid-cols-3 gap-2 sm:gap-3">
      {summarise(campaigns).map((stat) => (
        <div
          key={stat.label}
          className="min-w-0 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-3 sm:px-5 sm:py-4"
        >
          <dt className="eyebrow">{stat.label}</dt>
          <dd className="mt-1 font-display text-3xl font-medium tabular-nums sm:text-4xl">
            {stat.value.toLocaleString()}
          </dd>
          <dd className="hidden text-xs text-[var(--color-muted)] sm:block">{stat.hint}</dd>
        </div>
      ))}
    </dl>
  );
}
