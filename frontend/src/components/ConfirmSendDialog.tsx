import { useEffect, useId, useRef, useState } from "react";
import { describeDuration } from "../lib/sending";
import { Button } from "./ui/Button";

interface ConfirmSendDialogProps {
  open: boolean;
  recipients: number;
  sampleMessage: string | null;
  /** The latest template is still being checked: sending waits for it. */
  checking?: boolean;
  delaySeconds: number | null;
  sending: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/**
 * Last check before messaging real people: how many, what they'll get,
 * how long it takes, and a consent confirmation. A native <dialog>, so
 * focus is trapped while open and Escape cancels.
 */
export function ConfirmSendDialog({
  open,
  recipients,
  sampleMessage,
  checking = false,
  delaySeconds,
  sending,
  onConfirm,
  onCancel,
}: ConfirmSendDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [consent, setConsent] = useState(false);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setConsent(false);
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const people = `${recipients} ${recipients === 1 ? "person" : "people"}`;

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={onCancel}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-2xl border border-[var(--color-border)] bg-[var(--color-canvas)] p-6 text-[var(--color-ink)] backdrop:bg-[var(--color-backdrop)]"
    >
      <h2 id={titleId} className="font-display text-2xl font-medium mb-3">
        Send to {people}?
      </h2>
      <dl className="text-sm flex flex-col gap-3 mb-4">
        {checking && (
          <output className="block text-[var(--color-muted)]">Checking the latest message…</output>
        )}
        {!checking && sampleMessage !== null && (
          <div>
            <dt className="text-[var(--color-muted)] mb-1">The first person will receive</dt>
            <dd className="rounded-xl bg-[var(--color-surface)] p-3 whitespace-pre-wrap break-words">
              {sampleMessage}
            </dd>
          </div>
        )}
        {delaySeconds !== null && (
          <div>
            <dt className="text-[var(--color-muted)] inline">Estimated time: </dt>
            <dd className="inline">{describeDuration(recipients * delaySeconds)}</dd>
          </div>
        )}
      </dl>
      <label className="flex items-start gap-2 text-sm mb-5">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
          className="mt-0.5"
        />
        <span>I have these recipients' consent to message them.</span>
      </label>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel} disabled={sending}>
          Cancel
        </Button>
        <Button onClick={onConfirm} disabled={!consent || sending || checking}>
          {sending ? "Starting…" : `Send to ${people}`}
        </Button>
      </div>
    </dialog>
  );
}
