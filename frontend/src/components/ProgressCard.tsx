import { useCampaign } from "../hooks/useCampaigns";
import { Card } from "./ui/Card";
import { Badge } from "./ui/Badge";
import { CAMPAIGN_STATUS_TONE } from "../lib/campaignStatus";

interface ProgressCardProps {
  campaignId: string;
  eyebrow?: string;
}

export function ProgressCard({ campaignId, eyebrow }: ProgressCardProps) {
  const { data } = useCampaign(campaignId);

  if (!data) return null;

  const percent = data.total === 0 ? 0 : Math.round(((data.sent + data.failed) / data.total) * 100);

  return (
    <Card eyebrow={eyebrow} title="Send progress">
      <div className="flex items-center justify-between mb-3">
        <span aria-live="polite">
          <Badge tone={CAMPAIGN_STATUS_TONE[data.status]}>{data.status}</Badge>
        </span>
        <span className="font-mono text-xs text-[var(--color-muted)]">{percent}%</span>
      </div>

      {/* A styled div: <progress> can't be styled consistently across browsers. */}
      {/* oxlint-disable-next-line jsx-a11y/prefer-tag-over-role */}
      <div role="progressbar"
        aria-label="Messages attempted"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-valuetext={`${data.sent + data.failed} of ${data.total} attempted`}
        className="w-full h-2.5 rounded-full bg-[var(--color-canvas)] overflow-hidden"
      >
        <div
          className="h-full rounded-full bg-[var(--color-accent)] transition-all duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>

      <div className="flex gap-4 mt-3 text-sm text-[var(--color-muted)]">
        <span>{data.sent} sent</span>
        {data.unconfirmed > 0 && (
          <span title="Sent, but WhatsApp didn't show a tick in time">
            ({data.unconfirmed} unconfirmed)
          </span>
        )}
        {data.failed > 0 && <span className="text-[var(--color-danger)]">{data.failed} failed</span>}
        <span>{data.total} total</span>
      </div>

      {data.current_contact && data.status === "running" && (
        <p className="text-xs text-[var(--color-muted)] mt-2">
          Sending to <span className="font-mono">{data.current_contact}</span>…
        </p>
      )}

      {data.last_error && (
        <p className="text-xs text-[var(--color-danger)] mt-2">
          Last failure: <span className="font-mono">{data.last_error}</span>
        </p>
      )}
    </Card>
  );
}