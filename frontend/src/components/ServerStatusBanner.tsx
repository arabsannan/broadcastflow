import { useHealth } from "../hooks/useHealth";
import { NETWORK_MESSAGE } from "../lib/apiErrors";

/** App-wide warning shown while the backend can't be reached. */
export function ServerStatusBanner() {
  const health = useHealth();
  if (!health.isError) return null;

  return (
    <div
      role="alert"
      className="mb-6 rounded-lg border border-[var(--color-danger)]/30 bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]"
    >
      {NETWORK_MESSAGE} This page will update when it is back.
    </div>
  );
}
