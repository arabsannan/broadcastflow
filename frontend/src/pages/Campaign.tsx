import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCreateCampaign } from "../hooks/useCampaigns";
import { useConfig } from "../hooks/useConfig";
import { usePreview } from "../hooks/usePreview";
import { useWhatsAppStatus } from "../hooks/useWhatsAppStatus";
import { getErrorMessage } from "../lib/apiErrors";
import { sendBlocker } from "../lib/sending";
import { DEFAULT_FIELDS } from "../lib/templateFields";
import type { UploadResponse } from "../types";
import { ConfirmSendDialog } from "../components/ConfirmSendDialog";
import { ConnectionCard } from "../components/ConnectionCard";
import { PreviewCard } from "../components/PreviewCard";
import { TemplateEditor } from "../components/TemplateEditor";
import { UploadCard } from "../components/UploadCard";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";

export function Campaign() {
  const [upload, setUpload] = useState<UploadResponse | null>(null);
  const [template, setTemplate] = useState("Hi {{name}}, ");
  const [confirming, setConfirming] = useState(false);
  const sendButton = useRef<HTMLButtonElement>(null);
  const navigate = useNavigate();

  const send = useCreateCampaign();
  const preview = usePreview(upload?.import_id ?? null, template);
  const whatsapp = useWhatsAppStatus();
  const config = useConfig();

  const previewReady = preview.data !== undefined && !preview.isStale;
  const blocker = upload && template.trim() && !previewReady
    ? "Checking the template…"
    : sendBlocker({
        hasUpload: upload !== null,
        validCount: upload?.valid_count ?? 0,
        template,
        unknownPlaceholders: preview.data?.unknown_placeholders ?? [],
        tooLong: preview.data?.too_long ?? 0,
        connected: whatsapp.data?.state === "connected",
      });

  function closeDialog() {
    setConfirming(false);
    sendButton.current?.focus(); // back to where the user was (if still enabled)
  }

  function confirmSend() {
    if (!upload) return;
    send.mutate(
      { importId: upload.import_id, template },
      {
        // Follow the campaign on its own page; leaving the form behind also
        // means it can't be submitted twice.
        onSuccess: (campaign) => navigate(`/campaigns/${campaign.id}`),
        onError: closeDialog,
      }
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <PageHeader
        eyebrow="Four steps"
        title="New campaign"
        description="Upload contacts, write one message, check it, and send it to everyone."
      />

      <UploadCard
        onUploaded={setUpload}
      />
      <TemplateEditor
        value={template}
        onChange={setTemplate}
        fields={upload?.fields ?? DEFAULT_FIELDS}
      />
      {upload && (
        <PreviewCard preview={preview} template={template} importId={upload.import_id} />
      )}
      {upload && <ConnectionCard eyebrow="Before sending" />}

      {upload && (
        <Card>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-[var(--color-muted)]" aria-live="polite">
              {blocker ?? (
                <>
                  Ready to send to <span className="font-mono">{upload.valid_count}</span>{" "}
                  recipients.
                </>
              )}
            </p>
            <Button
              ref={sendButton}
              onClick={() => setConfirming(true)}
              disabled={blocker !== null || send.isPending}
            >
              Review and send
            </Button>
          </div>
          {send.isError && (
            <p role="alert" className="text-sm text-[var(--color-danger)] mt-3">
              {getErrorMessage(send.error)}
            </p>
          )}
        </Card>
      )}

      {upload && (
        <ConfirmSendDialog
          open={confirming}
          recipients={upload.valid_count}
          sampleMessage={preview.data?.items[0]?.rendered_message ?? null}
          delaySeconds={config.data?.message_delay_seconds ?? null}
          sending={send.isPending}
          onConfirm={confirmSend}
          onCancel={closeDialog}
        />
      )}
    </div>
  );
}
