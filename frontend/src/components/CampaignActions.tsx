import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCancelCampaign, useResumeCampaign, useRetryFailed } from "../hooks/useCampaigns";
import { useConfig } from "../hooks/useConfig";
import { getErrorMessage } from "../lib/apiErrors";
import { canResumeCampaign, isActiveCampaign } from "../lib/campaignStatus";
import { campaignExportUrl } from "../services/api";
import type { CampaignStatus } from "../types";
import { ConfirmSendDialog } from "./ConfirmSendDialog";
import { Button } from "./ui/Button";

type SendAction = "resume" | "retry";

/** Cancel, Resume, Retry failed and Export for one campaign. Resume and
 *  Retry message people, so both ask for confirmation first. */
export function CampaignActions({ campaign }: { campaign: CampaignStatus }) {
  const navigate = useNavigate();
  const config = useConfig();
  const cancel = useCancelCampaign();
  const resume = useResumeCampaign();
  const retry = useRetryFailed();
  const [confirming, setConfirming] = useState<SendAction | null>(null);
  const lastTrigger = useRef<HTMLButtonElement | null>(null);

  const active = isActiveCampaign(campaign.status);
  const notReached = campaign.total - campaign.sent - campaign.failed;
  const failure = cancel.error ?? resume.error ?? retry.error;
  const sending = resume.isPending || retry.isPending;

  function open(action: SendAction, trigger: HTMLButtonElement) {
    lastTrigger.current = trigger;
    setConfirming(action);
  }

  function close() {
    setConfirming(null);
    lastTrigger.current?.focus();
  }

  function confirm() {
    if (confirming === "resume") {
      resume.mutate(campaign.id, { onSettled: close });
    } else if (confirming === "retry") {
      retry.mutate(campaign.id, {
        onSuccess: (created) => navigate(`/campaigns/${created.id}`),
        onSettled: () => setConfirming(null),
      });
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        {active && (
          <Button
            variant="danger"
            onClick={() => cancel.mutate(campaign.id)}
            disabled={cancel.isPending}
          >
            {cancel.isPending ? "Cancelling…" : "Cancel sending"}
          </Button>
        )}
        {canResumeCampaign(campaign.status) && notReached > 0 && (
          <Button onClick={(e) => open("resume", e.currentTarget)} disabled={sending}>
            Resume ({notReached} not yet sent)
          </Button>
        )}
        {!active && campaign.failed > 0 && (
          <Button
            variant="secondary"
            onClick={(e) => open("retry", e.currentTarget)}
            disabled={sending}
          >
            Retry {campaign.failed} failed
          </Button>
        )}
        <a
          href={campaignExportUrl(campaign.id)}
          download
          className="px-4 py-2 rounded-lg text-sm font-medium border border-[var(--color-border)] bg-white hover:bg-[var(--color-surface)]"
        >
          Export CSV
        </a>
      </div>
      {failure && (
        <p role="alert" className="text-sm text-[var(--color-danger)]">
          {getErrorMessage(failure)}
        </p>
      )}
      <ConfirmSendDialog
        open={confirming !== null}
        recipients={confirming === "retry" ? campaign.failed : notReached}
        sampleMessage={null}
        delaySeconds={config.data?.message_delay_seconds ?? null}
        sending={sending}
        onConfirm={confirm}
        onCancel={close}
      />
    </div>
  );
}
