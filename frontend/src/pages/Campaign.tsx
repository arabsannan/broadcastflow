import { useId, useRef, useState } from "react";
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
  const [name, setName] = useState("");
  const [confirming, setConfirming] = useState(false);
  const nameId = useId();
  const sendButton = useRef<HTMLButtonElement>(null);
  const navigate = useNavigate();

  const send = useCreateCampaign();
  const preview = usePreview(upload?.import_id ?? null, template);
  const whatsapp = useWhatsAppStatus();
  const config = useConfig();

  const previewReady = preview.data !== undefined && !preview.isStale && !preview.isPlaceholderData;
  const checking = Boolean(upload && template.trim()) && !previewReady;
  // While typing, the send bar keeps the last check's answer instead of
  // flashing "Checking…"; only the very first check has nothing to show yet.
  // The confirm dialog still waits for the latest check before it can send.
  const blocker = checking && preview.data === undefined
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
      // Blank means the backend names it by date and time.
      { importId: upload.import_id, template, name: name.trim() || undefined },
      {
        // Follow the campaign on its own page; leaving the form behind also
        // means it can't be submitted twice.
        onSuccess: (campaign) => navigate(`/campaigns/${campaign.id}`),
        onError: closeDialog,
      }
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6">
      <PageHeader title="New campaign" />

      {/* Two columns on wide screens: set up on the left, check and send on
          the right. Below lg the columns stack in the same order. */}
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-6">
          <UploadCard onUploaded={setUpload} />
          <TemplateEditor
            value={template}
            onChange={setTemplate}
            fields={upload?.fields ?? DEFAULT_FIELDS}
          />
        </div>

        <div className="flex min-w-0 flex-col gap-6">
          {upload ? (
            <>
              <PreviewCard preview={preview} template={template} importId={upload.import_id} />
              <ConnectionCard eyebrow="Before sending" />
              <Card>
                <div className="flex flex-col gap-1 text-sm mb-4">
                  <label htmlFor={nameId}>Campaign name (optional)</label>
                  <input
                    id={nameId}
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    maxLength={config.data?.max_campaign_name_length}
                    placeholder="Named by date and time if left blank"
                    className="field"
                  />
                </div>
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
            </>
          ) : (
            <Card eyebrow="Step 3" title="Preview">
              <p className="text-sm text-[var(--color-muted)]">
                Upload your contacts to see each message exactly as it will be sent.
              </p>
            </Card>
          )}
        </div>
      </div>

      {upload && (
        <ConfirmSendDialog
          // A problem found by the latest check closes the dialog; the send bar says why.
          open={confirming && blocker === null}
          recipients={upload.valid_count}
          sampleMessage={preview.data?.items[0]?.rendered_message ?? null}
          checking={checking}
          delaySeconds={config.data?.message_delay_seconds ?? null}
          sending={send.isPending}
          onConfirm={confirmSend}
          onCancel={closeDialog}
        />
      )}
    </div>
  );
}
