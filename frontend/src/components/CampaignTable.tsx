import { Link } from "react-router-dom";
import type { CampaignStatus } from "../types";
import { Badge } from "./ui/Badge";
import { CAMPAIGN_STATUS_TONE } from "../lib/campaignStatus";

interface CampaignTableProps {
  campaigns: CampaignStatus[];
}

export const NO_CAMPAIGNS = 'No campaigns yet. Start one from "New Campaign".';

/** The campaigns as a table. Loading, error and empty states are the
 *  caller's job (see QueryView). */
export function CampaignTable({ campaigns }: CampaignTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm min-w-[32rem]">
        <caption className="sr-only">Campaigns, newest first</caption>
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide text-[var(--color-muted)] border-b border-[var(--color-border)]">
            <th scope="col" className="py-2 font-medium">Campaign</th>
            <th scope="col" className="py-2 font-medium">Status</th>
            <th scope="col" className="py-2 font-medium">Sent</th>
            <th scope="col" className="py-2 font-medium">Failed</th>
            <th scope="col" className="py-2 font-medium">Created</th>
          </tr>
        </thead>
        <tbody>
          {campaigns.map((c) => (
            <tr key={c.id} className="border-b border-[var(--color-border)] last:border-0">
              <td className="py-3 font-medium">
                <Link to={`/campaigns/${c.id}`} className="hover:underline">
                  {c.name}
                </Link>
              </td>
              <td className="py-3">
                <Badge tone={CAMPAIGN_STATUS_TONE[c.status]}>{c.status}</Badge>
              </td>
              <td className="py-3 font-mono">{c.sent}/{c.total}</td>
              <td className="py-3 font-mono">{c.failed}</td>
              <td className="py-3 text-[var(--color-muted)]">
                {new Date(c.created_at).toLocaleString()}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
