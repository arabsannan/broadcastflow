import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { connectWhatsApp, getWhatsAppStatus, listCampaigns } from "../services/api";
import type { WhatsAppState } from "../types";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { Badge } from "../components/ui/Badge";
import { CampaignTable } from "../components/CampaignTable";

const STATE_BADGE: Record<WhatsAppState, { label: string; tone: "signal" | "danger" | "muted" }> = {
  disconnected: { label: "Not connected", tone: "muted" },
  starting: { label: "Opening…", tone: "muted" },
  awaiting_qr: { label: "Waiting for login", tone: "muted" },
  connected: { label: "Connected", tone: "signal" },
  error: { label: "Error", tone: "danger" },
};

const IN_PROGRESS: ReadonlySet<WhatsAppState> = new Set(["starting", "awaiting_qr"]);

export function Dashboard() {
  const queryClient = useQueryClient();

  const status = useQuery({
    queryKey: ["whatsapp-status"],
    queryFn: getWhatsAppStatus,
    // Poll quickly while a connection is being set up, so the QR login is
    // picked up promptly; otherwise a relaxed interval is enough.
    refetchInterval: (query) =>
      query.state.data && IN_PROGRESS.has(query.state.data.state) ? 1000 : 5000,
  });

  const connect = useMutation({
    mutationFn: connectWhatsApp,
    onSuccess: (data) => queryClient.setQueryData(["whatsapp-status"], data),
  });

  const state = status.data?.state ?? "disconnected";
  const connecting = connect.isPending || IN_PROGRESS.has(state);
  const badge = STATE_BADGE[state];

  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: listCampaigns });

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
        <CampaignTable campaigns={(campaigns.data ?? []).slice(0, 5)} />
      </Card>
    </div>
  );
}
