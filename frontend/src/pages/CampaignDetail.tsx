import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { useCampaign } from "../hooks/useCampaigns";
import { isActiveCampaign } from "../lib/campaignStatus";
import { CampaignActions } from "../components/CampaignActions";
import { ProgressCard } from "../components/ProgressCard";
import { RecipientTable } from "../components/RecipientTable";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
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
    <div className="flex flex-col gap-6">
      <Link
        to="/history"
        className="w-fit text-sm font-medium text-[var(--color-primary)] hover:underline"
      >
        ← All campaigns
      </Link>
      <QueryView query={campaign} noun="the campaign">
        {(data) => (
          <>
            <PageHeader
              titleRef={heading}
              eyebrow="Campaign"
              title={data.name}
              description={`Started ${new Date(data.created_at).toLocaleString()}`}
            />
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
              <div className="lg:col-span-3">
                <ProgressCard campaignId={id} eyebrow="Progress" />
              </div>
              <Card eyebrow="Actions" title="What next" className="lg:col-span-2">
                <CampaignActions campaign={data} />
              </Card>
            </div>
            <Card eyebrow="Recipients" title="Who got what">
              <RecipientTable campaignId={id} active={isActiveCampaign(data.status)} />
            </Card>
          </>
        )}
      </QueryView>
    </div>
  );
}
