import type { CampaignStatus } from "../types";

export interface Stat {
  label: string;
  value: number;
  hint: string;
}

/** Totals across every campaign, derived from the campaign list. */
export function summarise(campaigns: CampaignStatus[]): Stat[] {
  const sum = (pick: (c: CampaignStatus) => number) =>
    campaigns.reduce((total, c) => total + pick(c), 0);
  return [
    { label: "Campaigns", value: campaigns.length, hint: "sent from this computer" },
    { label: "Messages sent", value: sum((c) => c.sent), hint: "across all campaigns" },
    { label: "Failed sends", value: sum((c) => c.failed), hint: "can be retried" },
  ];
}
