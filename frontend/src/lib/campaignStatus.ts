import type { BadgeTone } from "../components/ui/Badge";
import type { CampaignRunStatus, RecipientStatus } from "../types";

/** Badge colour for each campaign status. Typed as a Record so a new status
 *  can't be added to the API types without choosing its colour here. */
export const CAMPAIGN_STATUS_TONE: Record<CampaignRunStatus, BadgeTone> = {
  pending: "muted",
  running: "primary",
  completed: "signal",
  failed: "danger",
  cancelled: "muted",
  interrupted: "warning",
};

const ACTIVE: ReadonlySet<CampaignRunStatus> = new Set(["pending", "running"]);

/** Pending or running: the campaign may still change, so views keep polling. */
export function isActiveCampaign(status: CampaignRunStatus): boolean {
  return ACTIVE.has(status);
}

/** Stopped campaigns that may still have people left to send to. */
const RESUMABLE: ReadonlySet<CampaignRunStatus> = new Set(["failed", "cancelled", "interrupted"]);

export function canResumeCampaign(status: CampaignRunStatus): boolean {
  return RESUMABLE.has(status);
}

/** How each recipient outcome is shown. Typed so every status has a label. */
export const RECIPIENT_STATUS: Record<RecipientStatus, { label: string; tone: BadgeTone }> = {
  pending: { label: "Waiting", tone: "muted" },
  sending: { label: "Sending", tone: "primary" },
  sent: { label: "Sent", tone: "signal" },
  sent_unconfirmed: { label: "Sent (unconfirmed)", tone: "muted" },
  failed: { label: "Failed", tone: "danger" },
  unknown: { label: "Unknown: may have been sent", tone: "warning" },
};
