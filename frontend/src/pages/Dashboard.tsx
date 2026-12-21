import { Link } from "react-router-dom";
import { useCampaigns } from "../hooks/useCampaigns";
import { greeting, longDate } from "../lib/greeting";
import { CampaignStats } from "../components/CampaignStats";
import { CampaignTable, NO_CAMPAIGNS } from "../components/CampaignTable";
import { ConnectionCard } from "../components/ConnectionCard";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { QueryView } from "../components/ui/QueryView";

export function Dashboard() {
  const campaigns = useCampaigns();
  const now = new Date();

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={longDate(now)}
        title={`${greeting(now)}.`}
        description="Personalised WhatsApp campaigns, sent from a spreadsheet."
      />

      <QueryView query={campaigns} noun="your campaign totals">
        {(list) => <CampaignStats campaigns={list} />}
      </QueryView>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <ConnectionCard />
        </div>
        <Card
          eyebrow="Recent"
          title="Latest campaigns"
          className="lg:col-span-3"
          action={
            <Link
              to="/history"
              className="shrink-0 text-sm font-medium text-[var(--color-primary)] hover:underline"
            >
              See all →
            </Link>
          }
        >
          <QueryView
            query={campaigns}
            noun="campaigns"
            isEmpty={(list) => list.length === 0}
            empty={NO_CAMPAIGNS}
          >
            {(list) => <CampaignTable campaigns={list.slice(0, 5)} />}
          </QueryView>
        </Card>
      </div>
    </div>
  );
}
