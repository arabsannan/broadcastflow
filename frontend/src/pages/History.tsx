import { useCampaigns } from "../hooks/useCampaigns";
import { Card } from "../components/ui/Card";
import { CampaignTable, NO_CAMPAIGNS } from "../components/CampaignTable";
import { PageHeader } from "../components/ui/PageHeader";
import { QueryView } from "../components/ui/QueryView";

export function History() {
  const campaigns = useCampaigns();

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="All campaigns"
        title="History"
        description="Every campaign you've sent, in one place."
      />

      <Card>
        <QueryView
          query={campaigns}
          noun="campaigns"
          isEmpty={(list) => list.length === 0}
          empty={NO_CAMPAIGNS}
        >
          {(list) => <CampaignTable campaigns={list} />}
        </QueryView>
      </Card>
    </div>
  );
}
