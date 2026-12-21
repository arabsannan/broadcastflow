import type { WhatsAppState, WhatsAppStatus } from "../types";
import {
  CONNECTING_STATES,
  useConnectWhatsApp,
  useDisconnectWhatsApp,
  useWhatsAppStatus,
} from "../hooks/useWhatsAppStatus";
import { useConfig } from "../hooks/useConfig";
import { getErrorMessage } from "../lib/apiErrors";
import type { BadgeTone } from "./ui/Badge";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";
import { QueryView } from "./ui/QueryView";

const STATE_COPY: Record<WhatsAppState, { label: string; tone: BadgeTone; guidance: string }> = {
  disconnected: {
    label: "Not connected",
    tone: "muted",
    guidance: "Connect to open WhatsApp Web in its own browser window.",
  },
  starting: {
    label: "Opening…",
    tone: "muted",
    guidance: "A browser window is opening WhatsApp Web. This can take a few seconds.",
  },
  awaiting_qr: {
    label: "Waiting for login",
    tone: "muted",
    guidance:
      "In the browser window, scan the QR code with WhatsApp on your phone " +
      "(Settings → Linked devices). You only need to do this once.",
  },
  connected: {
    label: "Connected",
    tone: "signal",
    guidance: "Ready to send.",
  },
  error: {
    label: "Couldn't connect",
    tone: "danger",
    guidance: "Something went wrong opening WhatsApp Web. Try again.",
  },
};

interface ConnectionCardProps {
  eyebrow?: string;
}

/** The WhatsApp connection: its state, what to do next, and Connect/Disconnect. */
export function ConnectionCard({ eyebrow = "Connection" }: ConnectionCardProps) {
  const status = useWhatsAppStatus();

  return (
    <Card eyebrow={eyebrow} title="WhatsApp Web">
      <QueryView query={status} noun="the WhatsApp connection">
        {(data) => <ConnectionDetails status={data} />}
      </QueryView>
    </Card>
  );
}

function ConnectionDetails({ status }: { status: WhatsAppStatus }) {
  const connect = useConnectWhatsApp();
  const disconnect = useDisconnectWhatsApp();
  const config = useConfig();
  const copy = STATE_COPY[status.state];
  const connecting = connect.isPending || CONNECTING_STATES.has(status.state);
  const failure = connect.error ?? disconnect.error;
  const guidance = guidanceFor(status, copy.guidance, config.data?.sender === "dry_run");

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div aria-live="polite">
          <Badge tone={copy.tone}>{copy.label}</Badge>
        </div>
        {status.state === "connected" ? (
          <Button
            variant="secondary"
            onClick={() => disconnect.mutate()}
            disabled={disconnect.isPending}
          >
            {disconnect.isPending ? "Disconnecting…" : "Disconnect"}
          </Button>
        ) : (
          <Button onClick={() => connect.mutate()} disabled={connecting}>
            {connecting ? "Connecting…" : status.state === "error" ? "Try again" : "Connect"}
          </Button>
        )}
      </div>
      <p className="text-sm text-[var(--color-muted)]">{guidance}</p>
      {failure && (
        <p role="alert" className="text-sm text-[var(--color-danger)]">
          {getErrorMessage(failure)}
        </p>
      )}
    </div>
  );
}

/** One line under the pill. The pill already names the state, so this says
 *  what to do next; for an error it gives the server's explanation. */
function guidanceFor(status: WhatsAppStatus, fallback: string, dryRun: boolean): string {
  if (status.state === "error") return status.message || fallback;
  if (!dryRun) return fallback;
  // Dry run (and the public demo): no browser opens and nothing is sent.
  if (status.state === "disconnected") {
    return "Connect to start a simulated WhatsApp session. No browser opens and nothing is sent.";
  }
  if (status.state === "connected") return "Ready to send. Dry run: no real messages are sent.";
  return fallback;
}
