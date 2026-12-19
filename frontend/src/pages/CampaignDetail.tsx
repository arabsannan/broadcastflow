import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { useCampaign } from "../hooks/useCampaigns";
import { isActiveCampaign } from "../lib/campaignStatus";
import { CampaignActions } from "../components/CampaignActions";
import { ProgressCard } from "../components/ProgressCard";
import { RecipientTable } from "../components/RecipientTable";
import { Card } from "../components/ui/Card";
import { QueryView } from "../components/ui/QueryView";

/** One campaign: live progress, actions and every recipient's outcome.
 *  Everything comes from the server, so a refresh mid-campaign keeps going. */
export function CampaignDetail() {
  const { id = "" } = useParams();
  const campaign = useCampaign(id);
  const heading = useRef<HTMLHeadingElement>(null);

  // Arriving here (e.g. right after sending) moves focus to the page title.
  useEffect(() => {
    heading.current?.focus();
  }, [id, campaign.isSuccess]);

  return (
    <div className="flex flex-col gap-6 max-w-4xl">
      <Link to="/history" className="text-sm text-[var(--color-muted)] hover:underline w-fit">
        ← All campaigns
      </Link>
      <QueryView query={campaign} noun="the campaign">
        {(data) => (
          <>
            <div>
              <h1 ref={heading} tabIndex={-1} className="font-display text-2xl font-bold">
                {data.name}
              </h1>
              <p className="text-sm text-[var(--color-muted)] mt-1">
                Started {new Date(data.created_at).toLocaleString()}
              </p>
            </div>
            <ProgressCard campaignId={id} eyebrow="Progress" />
            <CampaignActions campaign={data} />
            <Card eyebrow="Recipients" title="Who got what">
              <RecipientTable campaignId={id} active={isActiveCampaign(data.status)} />
            </Card>
          </>
        )}
      </QueryView>
    </div>
  );
}
