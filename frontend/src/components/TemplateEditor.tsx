import { useMemo } from "react";
import { Card } from "./ui/Card";

const PLACEHOLDER_PATTERN = /\{\{\s*(\w+)\s*\}\}/g;
// Mirrors MAX_TEMPLATE_LENGTH in backend/app/models/schemas.py.
const MAX_TEMPLATE_LENGTH = 4096;

interface TemplateEditorProps {
  value: string;
  onChange: (value: string) => void;
  /** Merge fields available from the uploaded file. */
  fields: string[];
}

export function TemplateEditor({ value, onChange, fields }: TemplateEditorProps) {
  const knownFields = useMemo(() => new Set(fields), [fields]);
  const placeholders = useMemo(() => {
    const found = new Set<string>();
    let match: RegExpExecArray | null;
    const pattern = new RegExp(PLACEHOLDER_PATTERN);
    while ((match = pattern.exec(value)) !== null) {
      found.add(match[1].toLowerCase());
    }
    return Array.from(found);
  }, [value]);

  return (
    <Card eyebrow="Step 2" title="Message template">
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={"Hi {{name}}, ..."}
        maxLength={MAX_TEMPLATE_LENGTH}
        rows={4}
        className="w-full font-mono text-sm border border-[var(--color-border)] rounded-lg p-3 resize-none focus:border-[var(--color-signal)]"
      />

      {placeholders.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-3">
          {placeholders.map((field) => (
            <span
              key={field}
              className={
                knownFields.has(field)
                  ? "merge-token"
                  : "font-mono text-xs px-1.5 py-0.5 rounded bg-amber-50 text-amber-700"
              }
            >
              {"{{" + field + "}}"}
              {!knownFields.has(field) && " — not in your contacts"}
            </span>
          ))}
        </div>
      )}

      <p className="text-xs text-[var(--color-muted)] mt-3 flex flex-wrap gap-1 items-center">
        Available fields:
        {fields.map((field) => (
          <span key={field} className="merge-token">
            {"{{" + field + "}}"}
          </span>
        ))}
      </p>
    </Card>
  );
}
