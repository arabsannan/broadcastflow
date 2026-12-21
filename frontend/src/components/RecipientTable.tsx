import { useId, useState } from "react";
import { RECIPIENTS_PAGE_SIZE, useRecipients } from "../hooks/useCampaigns";
import { RECIPIENT_STATUS } from "../lib/campaignStatus";
import type { RecipientStatus } from "../types";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { QueryView } from "./ui/QueryView";

const FILTERS = Object.keys(RECIPIENT_STATUS) as RecipientStatus[];

interface RecipientTableProps {
  campaignId: string;
  /** While the campaign is sending, the table refreshes itself. */
  active: boolean;
}

/** Every recipient of a campaign with their outcome, filterable and paged. */
export function RecipientTable({ campaignId, active }: RecipientTableProps) {
  const [status, setStatus] = useState<RecipientStatus | null>(null);
  const [offset, setOffset] = useState(0);
  const filterId = useId();
  const recipients = useRecipients(campaignId, { status, offset, active });

  function changeFilter(value: string) {
    setStatus(value === "" ? null : (value as RecipientStatus));
    setOffset(0);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-2 text-sm">
        <label htmlFor={filterId}>Show</label>
        <select
          id={filterId}
          value={status ?? ""}
          onChange={(e) => changeFilter(e.target.value)}
          className="border border-[var(--color-border)] rounded-lg px-2 py-1 bg-white"
        >
          <option value="">Everyone</option>
          {FILTERS.map((s) => (
            <option key={s} value={s}>
              {RECIPIENT_STATUS[s].label}
            </option>
          ))}
        </select>
      </div>

      <QueryView
        query={recipients}
        noun="recipients"
        isEmpty={(page) => page.total === 0}
        empty={status ? "Nobody with this status." : "This campaign has no recipients."}
      >
        {(page) => (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm min-w-[32rem]">
                <caption className="sr-only">Recipients and the outcome of each message</caption>
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-[var(--color-muted)] border-b border-[var(--color-border)]">
                    <th scope="col" className="py-2 pr-4 font-medium">Name</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Phone</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Status</th>
                    <th scope="col" className="py-2 font-medium">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((r) => (
                    <tr key={r.phone} className="border-b border-[var(--color-border)] last:border-0">
                      <td className="py-2 pr-4">{r.name}</td>
                      <td className="py-2 pr-4 font-mono text-xs">{r.phone}</td>
                      <td className="py-2 pr-4">
                        <Badge tone={RECIPIENT_STATUS[r.status].tone}>
                          {RECIPIENT_STATUS[r.status].label}
                        </Badge>
                      </td>
                      <td className="py-2 text-[var(--color-muted)]">{r.error ?? ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager
              offset={page.offset}
              shown={page.items.length}
              total={page.total}
              onChange={setOffset}
            />
          </>
        )}
      </QueryView>
    </div>
  );
}

function Pager({
  offset,
  shown,
  total,
  onChange,
}: {
  offset: number;
  shown: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  if (total <= RECIPIENTS_PAGE_SIZE) return null;
  return (
    <div className="flex items-center justify-between text-sm text-[var(--color-muted)]">
      <span>
        {offset + 1}–{offset + shown} of {total}
      </span>
      <div className="flex gap-2">
        <Button
          variant="secondary"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - RECIPIENTS_PAGE_SIZE))}
        >
          Previous
        </Button>
        <Button
          variant="secondary"
          disabled={offset + shown >= total}
          onClick={() => onChange(offset + RECIPIENTS_PAGE_SIZE)}
        >
          Next
        </Button>
      </div>
    </div>
  );
}
