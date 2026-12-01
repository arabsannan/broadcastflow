import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { getErrorMessage } from "../../lib/apiErrors";
import { Button } from "./Button";

interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  /** What is loading, for the status text: "campaigns" -> "Loading campaigns…". */
  noun: string;
  isEmpty?: (data: T) => boolean;
  empty?: ReactNode;
  children: (data: T) => ReactNode;
}

/**
 * Renders exactly one of four states for a query: loading, error (with the
 * server's message and a Retry button), empty, or the data. Keeps showing
 * the last data during background refreshes.
 */
export function QueryView<T>({ query, noun, isEmpty, empty, children }: QueryViewProps<T>) {
  if (query.data !== undefined) {
    if (isEmpty?.(query.data)) {
      return <div className="text-sm text-[var(--color-muted)]">{empty}</div>;
    }
    return <>{children(query.data)}</>;
  }

  if (query.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p className="text-sm text-[var(--color-danger)]">
          Couldn't load {noun}. {getErrorMessage(query.error)}
        </p>
        <Button variant="secondary" onClick={() => void query.refetch()}>
          Retry
        </Button>
      </div>
    );
  }

  return (
    <p role="status" className="text-sm text-[var(--color-muted)]">
      Loading {noun}…
    </p>
  );
}
