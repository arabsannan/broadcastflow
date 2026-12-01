import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { uploadContacts } from "../services/api";
import { getErrorMessage } from "../lib/apiErrors";
import { COUNTRY_OPTIONS } from "../lib/countries";
import type { UploadResponse } from "../types";
import { Card } from "./ui/Card";
import { Badge } from "./ui/Badge";

interface UploadCardProps {
  onUploaded: (result: UploadResponse) => void;
}

export function UploadCard({ onUploaded }: UploadCardProps) {
  const [file, setFile] = useState<File | null>(null);
  const [region, setRegion] = useState("");

  const mutation = useMutation({
    mutationFn: ({ file, region }: { file: File; region: string }) =>
      uploadContacts(file, region || undefined),
    onSuccess: onUploaded,
  });

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const chosen = e.target.files?.[0];
    if (!chosen) return;
    setFile(chosen);
    mutation.mutate({ file: chosen, region });
  }

  function handleRegionChange(e: React.ChangeEvent<HTMLSelectElement>) {
    setRegion(e.target.value);
    // Re-read the chosen file so its numbers are checked against the new country.
    if (file) mutation.mutate({ file, region: e.target.value });
  }

  return (
    <Card eyebrow="Step 1" title="Upload contacts">
      <label className="flex flex-col gap-1 text-sm mb-4">
        <span>Default country for numbers without +</span>
        <select
          value={region}
          onChange={handleRegionChange}
          className="border border-[var(--color-border)] rounded-lg px-3 py-2 bg-[var(--color-surface)] text-sm"
        >
          <option value="">None: every number must start with + and its country code</option>
          {COUNTRY_OPTIONS.map((country) => (
            <option key={country.code} value={country.code}>
              {country.name}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col items-center justify-center gap-2 border border-dashed border-[var(--color-border)] rounded-lg py-8 cursor-pointer hover:bg-[var(--color-surface)] transition-colors">
        <span className="text-sm text-[var(--color-muted)]">
          {file?.name ?? "Drop a .csv or .xlsx file, or click to browse"}
        </span>
        <span className="font-mono text-xs text-[var(--color-muted)]">
          requires "Name" and "Number" columns
        </span>
        <input
          type="file"
          accept=".csv,.xlsx"
          className="hidden"
          onChange={handleFileChange}
        />
      </label>

      {mutation.isPending && (
        <p className="text-sm text-[var(--color-muted)] mt-4">Reading file…</p>
      )}

      {mutation.isError && (
        <p role="alert" className="text-sm text-[var(--color-danger)] mt-4">
          {getErrorMessage(mutation.error)}
        </p>
      )}

      {mutation.data && (
        <div className="mt-4 flex flex-col gap-2">
          <div className="flex gap-2">
            <Badge tone="signal">✓ {mutation.data.valid_count} valid</Badge>
            {mutation.data.invalid_count > 0 && (
              <Badge tone="danger">⚠ {mutation.data.invalid_count} invalid</Badge>
            )}
          </div>
          {mutation.data.invalid_count > 0 && (
            <ul className="text-xs text-[var(--color-muted)] mt-1 space-y-0.5">
              {mutation.data.contacts
                .filter((c) => !c.valid)
                .slice(0, 5)
                .map((c, i) => (
                  <li key={i}>
                    <span className="font-mono">{c.name}</span> — {c.error}
                  </li>
                ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
