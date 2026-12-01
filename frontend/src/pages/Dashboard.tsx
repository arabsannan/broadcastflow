import type { WhatsAppState } from "../types";
import { useCampaigns } from "../hooks/useCampaigns";
import {
  CONNECTING_STATES,
  useConnectWhatsApp,
  useWhatsAppStatus,
} from "../hooks/useWhatsAppStatus";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { Badge } from "../components/ui/Badge";
import { CampaignTable, NO_CAMPAIGNS } from "../components/CampaignTable";
import { QueryView } from "../components/ui/QueryView";

const STATE_BADGE: Record<WhatsAppState, { label: string; tone: "signal" | "danger" | "muted" }> = {
  disconnected: { label: "Not connected", tone: "muted" },
  starting: { label: "Opening…", tone: "muted" },
  awaiting_qr: { label: "Waiting for login", tone: "muted" },
  connected: { label: "Connected", tone: "signal" },
  error: { label: "Error", tone: "danger" },
};

export function Dashboard() {
  const status = useWhatsAppStatus();
  const connect = useConnectWhatsApp();

  const state = status.data?.state ?? "disconnected";
  const connecting = connect.isPending || CONNECTING_STATES.has(state);
  const badge = STATE_BADGE[state];

  const campaigns = useCampaigns();

  return (
    <div className="flex flex-col gap-6 max-w-3xl">
      <div>
        <h1 className="font-display text-2xl font-bold">Dashboard</h1>
        <p className="text-sm text-[var(--color-muted)] mt-1">
          Personalized WhatsApp campaigns, sent from a spreadsheet.
        </p>
      </div>

      <Card eyebrow="Connection" title="WhatsApp Web">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Badge tone={badge.tone}>{badge.label}</Badge>
            <span className="text-sm text-[var(--color-muted)]">
              {status.data?.message}
            </span>
          </div>
          {state !== "connected" && (
            <Button onClick={() => connect.mutate()} disabled={connecting}>
              {connecting ? "Connecting…" : state === "error" ? "Try again" : "Connect"}
            </Button>
          )}
        </div>
        {connecting && (
          <p className="text-xs text-[var(--color-muted)] mt-3">
            A browser window will open. Scan the QR code with WhatsApp on your phone
            (only needed once).
          </p>
        )}
      </Card>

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
