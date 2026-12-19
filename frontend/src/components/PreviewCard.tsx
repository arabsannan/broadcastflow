import type { PreviewQuery } from "../hooks/usePreview";
import { getErrorMessage } from "../lib/apiErrors";
import type { PreviewItem } from "../types";
import { Card } from "./ui/Card";

interface PreviewCardProps {
  preview: PreviewQuery;
  template: string;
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

export function PreviewCard({ preview, template }: PreviewCardProps) {
  const data = preview.data;

  return (
    <Card eyebrow="Step 3" title="Preview">
      {!template.trim() && (
        <p className="text-sm text-[var(--color-muted)]">
          Start typing a template above to see it rendered here.
        </p>
      )}
      {template.trim() && !data && !preview.isError && (
        <p role="status" className="text-sm text-[var(--color-muted)]">
          Rendering preview…
        </p>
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
        <p key={field} role="status" className="text-sm text-amber-700 mb-3">
          {count} {count === 1 ? "contact has" : "contacts have"} no value for{" "}
          <span className="merge-token">{"{{" + field + "}}"}</span>. Their message will have a
          gap there.
        </p>
      ))}
      {data && (
        <div
          className={`flex flex-col gap-3 ${preview.isStale || preview.isFetching ? "opacity-60" : ""}`}
          aria-busy={preview.isStale || preview.isFetching}
        >
          {data.items.map((item) => (
            <div
              key={item.phone}
              className="border-b border-[var(--color-border)] last:border-0 pb-3 last:pb-0"
            >
              <p className="font-mono text-xs text-[var(--color-muted)] mb-1">
                {item.name} · {item.phone}
              </p>
              <RenderedMessage item={item} />
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
