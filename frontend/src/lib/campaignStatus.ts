import type { BadgeTone } from "../components/ui/Badge";
import type { CampaignRunStatus } from "../types";

/** Badge colour for each campaign status. Typed as a Record so a new status
 *  can't be added to the API types without choosing its colour here. */
export const CAMPAIGN_STATUS_TONE: Record<CampaignRunStatus, BadgeTone> = {
  pending: "muted",
  running: "signal",
  completed: "signal",
  failed: "danger",
  cancelled: "muted",
  interrupted: "danger",
};
