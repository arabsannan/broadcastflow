import { useState } from "react";
import { useCreateCampaign } from "../hooks/useCampaigns";
import { usePreview } from "../hooks/usePreview";
import { getErrorMessage } from "../lib/apiErrors";
import type { UploadResponse } from "../types";
import { UploadCard } from "../components/UploadCard";
import { TemplateEditor } from "../components/TemplateEditor";
import { DEFAULT_FIELDS } from "../lib/templateFields";
import { PreviewCard } from "../components/PreviewCard";
import { ProgressCard } from "../components/ProgressCard";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";

export function Campaign() {
  const [upload, setUpload] = useState<UploadResponse | null>(null);
  const [template, setTemplate] = useState("Hi {{name}}, ");
  const [campaignId, setCampaignId] = useState<string | null>(null);

  const send = useCreateCampaign();
  const preview = usePreview(upload?.import_id ?? null, template);

  // Once a campaign has started for this upload, keep Send disabled so a
  // second click can't start a duplicate. Uploading a new file resets it.
  const alreadyStarted = campaignId !== null;
  const canSend =
    Boolean(upload) && upload!.valid_count > 0 && template.trim().length > 0 && !alreadyStarted;

  return (
    <div className="flex flex-col gap-6 max-w-2xl">
      <div>
        <h1 className="font-display text-2xl font-bold">New campaign</h1>
        <p className="text-sm text-[var(--color-muted)] mt-1">
          Upload contacts, write one template, send to everyone.
        </p>
      </div>

      <UploadCard onUploaded={(result) => { setUpload(result); setCampaignId(null); }} />
      <TemplateEditor
        value={template}
        onChange={setTemplate}
        fields={upload?.fields ?? DEFAULT_FIELDS}
      />
      {upload && <PreviewCard preview={preview} template={template} />}

      {upload && (
        <Card>
          <div className="flex items-center justify-between">
            <p className="text-sm text-[var(--color-muted)]">
              Ready to send to <span className="font-mono">{upload.valid_count}</span> recipients.
            </p>
            <Button
              onClick={() =>
                send.mutate(
                  { importId: upload.import_id, template },
                  { onSuccess: (campaign) => setCampaignId(campaign.id) }
                )
              }
              disabled={!canSend || send.isPending}
            >
              {send.isPending ? "Starting…" : alreadyStarted ? "Campaign started" : "Send campaign"}
            </Button>
          </div>
          {send.isError && (
            <p role="alert" className="text-sm text-[var(--color-danger)] mt-3">
              {getErrorMessage(send.error)}
            </p>
          )}
        </Card>
      )}

      {campaignId && <ProgressCard campaignId={campaignId} />}
    </div>
  );
}
