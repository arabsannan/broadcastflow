import { useCampaigns } from "../hooks/useCampaigns";
import { ConnectionCard } from "../components/ConnectionCard";
import { Card } from "../components/ui/Card";
import { CampaignTable, NO_CAMPAIGNS } from "../components/CampaignTable";
import { QueryView } from "../components/ui/QueryView";

export function Dashboard() {
  const campaigns = useCampaigns();

  return (
    <div className="flex flex-col gap-6 max-w-3xl">
      <div>
        <h1 className="font-display text-2xl font-bold">Dashboard</h1>
        <p className="text-sm text-[var(--color-muted)] mt-1">
          Personalized WhatsApp campaigns, sent from a spreadsheet.
        </p>
      </div>

      <ConnectionCard />

      <Card eyebrow="Recent" title="Latest campaigns">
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
  );
}
