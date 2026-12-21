import { useConfig } from "../hooks/useConfig";

/** Shown on every page of the public demo, which can never send messages. */
export function DemoBanner() {
  const config = useConfig();
  if (config.data?.mode !== "demo") return null;

  return (
    <div className="border-b border-[var(--color-border)] bg-[var(--color-primary-soft)] px-4 py-2 text-center text-sm text-[var(--color-ink)]">
      <strong className="font-semibold">Demo mode: no messages are sent.</strong>{" "}
      Everyone shares this demo and its data is deleted after an hour, so please don't upload
      real contacts.
    </div>
  );
}
