import { useState } from "react";
import type { PreviewQuery } from "../hooks/usePreview";
import { getErrorMessage } from "../lib/apiErrors";
import type { PreviewItem } from "../types";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";

interface PreviewCardProps {
  preview: PreviewQuery;
  template: string;
  /** The upload being previewed; a new one starts again at the first sample. */
  importId: string;
}

/** Wraps occurrences of the contact's own values in the rendered message
 * with the emerald "resolved merge field" underline, so you can see at a
 * glance which part of the message came from the template being filled in. */
function highlightResolvedValues(message: string, values: string[]) {
  let result: (string | { resolved: string })[] = [message];

  for (const value of values) {
    if (!value) continue;
    result = result.flatMap((part) => {
      if (typeof part !== "string") return [part];
      return part.split(value).flatMap((chunk, i, arr) =>
        i < arr.length - 1 ? [chunk, { resolved: value }] : [chunk]
      );
    });
  }
  return result;
}

function RenderedMessage({ item }: { item: PreviewItem }) {
  const parts = highlightResolvedValues(item.rendered_message, [item.name, item.phone]);
  return (
    <p className="text-sm whitespace-pre-wrap break-words">
      {parts.map((part, i) =>
        typeof part === "string" ? (
          <span key={i}>{part}</span>
        ) : (
          <span key={i} className="merge-resolved font-medium">
            {part.resolved}
          </span>
        )
      )}
    </p>
  );
}

export function PreviewCard({ preview, template, importId }: PreviewCardProps) {
  const data = preview.data;
  const [position, setPosition] = useState(0);
  const [positionFor, setPositionFor] = useState(importId);

  // A new upload starts again at its first sample (reset during render, as
  // React recommends, so the old position is never shown for the new file).
  if (positionFor !== importId) {
    setPositionFor(importId);
    setPosition(0);
  }

  const count = data?.items.length ?? 0;
  // A newer response can have fewer samples: show its last one instead.
  const index = Math.min(position, Math.max(count - 1, 0));
  const item = data?.items[index];

  return (
    <Card eyebrow="Step 3" title="Preview">
      {!template.trim() && (
        <p className="text-sm text-[var(--color-muted)]">
          Start typing a template above to see it rendered here.
        </p>
      )}
      {template.trim() && !data && !preview.isError && (
        <output className="block text-sm text-[var(--color-muted)]">Rendering preview…</output>
      )}
      {preview.isError && (
        <p role="alert" className="text-sm text-[var(--color-danger)] mb-3">
          Couldn't preview the message. {getErrorMessage(preview.error)}
        </p>
      )}
      {data && data.too_long > 0 && (
        <p role="alert" className="text-sm text-[var(--color-danger)] mb-3">
          {data.too_long} message(s) would be longer than{" "}
          {data.max_message_length.toLocaleString()} characters. Shorten the template or the
          values it uses before sending.
        </p>
      )}
      {data && Object.entries(data.missing_values).map(([field, count]) => (
        <output key={field} className="block text-sm text-[var(--color-warning)] mb-3">
          {count} {count === 1 ? "contact has" : "contacts have"} no value for{" "}
          <span className="merge-token">{"{{" + field + "}}"}</span>. Their message will have a
          gap there.
        </output>
      ))}
      {item && (
        // The previous result stays put while the next one loads, then swaps in
        // place: no dimming, so typing doesn't make the card flicker.
        <div className="flex flex-col gap-3" aria-busy={preview.isStale || preview.isFetching}>
          <div>
            <p className="font-mono text-xs text-[var(--color-muted)] mb-1">
              {item.name} · {item.phone}
            </p>
            <RenderedMessage item={item} />
          </div>
          {count > 1 && (
            <div className="flex items-center justify-between gap-3 border-t border-[var(--color-border)] pt-3">
              <Button
                variant="secondary"
                aria-label="Previous sample"
                onClick={() => setPosition(index - 1)}
                disabled={index === 0}
              >
                Previous
              </Button>
              <output aria-live="polite" className="text-sm text-[var(--color-muted)]">
                {index + 1} of {count}
              </output>
              <Button
                variant="secondary"
                aria-label="Next sample"
                onClick={() => setPosition(index + 1)}
                disabled={index === count - 1}
              >
                Next
              </Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
