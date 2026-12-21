import { useId, useState, type DragEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { uploadContacts } from "../services/api";
import { useConfig } from "../hooks/useConfig";
import { getErrorMessage } from "../lib/apiErrors";
import { COUNTRY_OPTIONS } from "../lib/countries";
import { sampleContactsFile } from "../lib/sampleContacts";
import { ACCEPT_ATTRIBUTE, checkContactsFile, spreadsheetRow } from "../lib/uploadCheck";
import type { UploadResponse } from "../types";
import { Card } from "./ui/Card";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";

// A fixed name for screen readers; the visible text changes to the file name.
const FILE_INPUT_LABEL = "Choose a contacts file (.csv or .xlsx)";

interface UploadCardProps {
  onUploaded: (result: UploadResponse) => void;
}

export function UploadCard({ onUploaded }: UploadCardProps) {
  const [file, setFile] = useState<File | null>(null);
  const [region, setRegion] = useState("");
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const regionId = useId();
  const config = useConfig();

  const mutation = useMutation({
    mutationFn: ({ file, region }: { file: File; region: string }) =>
      uploadContacts(file, region || undefined),
    onSuccess: onUploaded,
  });

  function submit(chosen: File) {
    const problem = checkContactsFile(chosen, config.data?.max_upload_bytes ?? null);
    setLocalError(problem);
    if (problem) {
      mutation.reset();
      return;
    }
    setFile(chosen);
    mutation.mutate({ file: chosen, region });
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const chosen = e.target.files?.[0];
    // Clear the input so choosing the same file again (e.g. after fixing it)
    // still triggers a change.
    e.target.value = "";
    if (chosen) submit(chosen);
  }

  function handleDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped) submit(dropped);
  }

  function handleRegionChange(e: React.ChangeEvent<HTMLSelectElement>) {
    setRegion(e.target.value);
    // Re-read the chosen file so its numbers are checked against the new country.
    if (file) mutation.mutate({ file, region: e.target.value });
  }

  const invalid = (mutation.data?.contacts ?? [])
    .map((contact, index) => ({ contact, row: spreadsheetRow(index) }))
    .filter(({ contact }) => !contact.valid);
  const error = localError ?? (mutation.isError ? getErrorMessage(mutation.error) : null);

  return (
    <Card eyebrow="Step 1" title="Upload contacts">
      <div className="flex flex-col gap-1 text-sm mb-4">
        <label htmlFor={regionId}>Default country for numbers without +</label>
        <select
          id={regionId}
          value={region}
          onChange={handleRegionChange}
          className="field"
        >
          <option value="">None: numbers must start with +</option>
          {COUNTRY_OPTIONS.map((country) => (
            <option key={country.code} value={country.code}>
              {country.name}
            </option>
          ))}
        </select>
      </div>

      {/* Drag-and-drop is a mouse shortcut; the file input inside is the
          keyboard route, so drop handlers on this label are fine. */}
      {/* oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions */}
      <label
        onDragOver={(e) => {
          e.preventDefault(); // allow dropping here
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`flex flex-col items-center justify-center gap-2 border-2 border-dashed rounded-2xl py-10 px-4 text-center cursor-pointer transition-colors focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[var(--color-accent)] ${
          dragging
            ? "border-[var(--color-primary)] bg-[var(--color-primary-soft)]"
            : "border-[var(--color-border-strong)]/50 bg-[var(--color-raised)] hover:border-[var(--color-primary)]"
        }`}
      >
        <span className="text-sm text-[var(--color-muted)]">
          {file?.name ?? "Drop a .csv or .xlsx file, or click to browse"}
        </span>
        <span className="font-mono text-xs text-[var(--color-muted)]">
          requires "Name" and "Number" columns
        </span>
        {/* Visually hidden but still focusable and reachable by keyboard. */}
        <input
          type="file"
          accept={ACCEPT_ATTRIBUTE}
          aria-label={FILE_INPUT_LABEL}
          className="sr-only"
          onChange={handleFileChange}
        />
      </label>

      {config.data?.mode === "demo" && (
        <div className="mt-3 flex justify-center">
          <Button
            variant="secondary"
            onClick={() => submit(sampleContactsFile())}
            disabled={mutation.isPending}
          >
            Try with sample contacts
          </Button>
        </div>
      )}

      {mutation.isPending && (
        <output className="block text-sm text-[var(--color-muted)] mt-4">Reading file…</output>
      )}

      {error && (
        <p role="alert" className="text-sm text-[var(--color-danger)] mt-4">
          {error}
        </p>
      )}

      {mutation.data && !localError && (
        <div className="mt-4 flex flex-col gap-2">
          <output className="flex gap-2">
            <Badge tone="signal">✓ {mutation.data.valid_count} valid</Badge>
            {mutation.data.invalid_count > 0 && (
              <Badge tone="danger">⚠ {mutation.data.invalid_count} invalid</Badge>
            )}
          </output>
          {invalid.length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer text-[var(--color-muted)]">
                Show the {invalid.length} row{invalid.length === 1 ? "" : "s"} that won't be sent
              </summary>
              <ul className="mt-2 max-h-64 overflow-y-auto text-xs text-[var(--color-muted)] space-y-1">
                {invalid.map(({ contact, row }) => (
                  <li key={row}>
                    <span className="font-mono">Row {row}</span>:{" "}
                    <span className="font-mono">{contact.name}</span> ({contact.error})
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </Card>
  );
}
