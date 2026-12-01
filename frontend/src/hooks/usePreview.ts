import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { previewTemplate } from "../services/api";
import { queryKeys } from "./queryKeys";
import { useDebouncedValue } from "./useDebouncedValue";

export const PREVIEW_DEBOUNCE_MS = 300;

/**
 * The preview for an upload and template, fetched once typing pauses.
 *
 * Keyed on the debounced template, so a slow earlier response can never
 * replace a newer one; the previous result stays visible while the next
 * loads. With no upload or an empty template there is no preview at all.
 */
export function usePreview(importId: string | null, template: string) {
  const debounced = useDebouncedValue(template, PREVIEW_DEBOUNCE_MS);
  const enabled = Boolean(importId) && debounced.trim() !== "" && template.trim() !== "";

  const query = useQuery({
    queryKey: queryKeys.preview(importId ?? "", debounced),
    queryFn: () => previewTemplate(importId ?? "", debounced),
    enabled,
    placeholderData: keepPreviousData,
  });

  // A disabled query can still hold placeholder data from an earlier key.
  return { ...query, data: enabled ? query.data : undefined, isStale: debounced !== template };
}

export type PreviewQuery = ReturnType<typeof usePreview>;
