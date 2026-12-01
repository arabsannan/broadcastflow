import { isAxiosError } from "axios";

const FALLBACK_MESSAGE = "Something went wrong. Please try again.";
export const NETWORK_MESSAGE =
  "Can't reach the BroadcastFlow server. Check that the backend is running.";

interface FieldError {
  loc?: unknown[];
  msg?: unknown;
}

/**
 * Turns an API call failure into a message a user can act on.
 *
 * The backend returns errors as `{ detail, code }`: `detail` is a
 * human-readable sentence, except for request validation errors (422),
 * where it is a list of field errors (see backend/app/core/errors.py).
 */
export function getErrorMessage(error: unknown): string {
  if (!isAxiosError(error)) return FALLBACK_MESSAGE;
  if (!error.response) return NETWORK_MESSAGE;

  const detail = (error.response.data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) return describeFieldErrors(detail);
  return FALLBACK_MESSAGE;
}

/** "template: String should have at most 4096 characters" for each field. */
function describeFieldErrors(errors: FieldError[]): string {
  const parts = errors.map((e) => {
    // loc is e.g. ["body", "template"]; the first element is where it came from.
    const field = Array.isArray(e.loc) ? e.loc.slice(1).join(".") : "";
    const message = typeof e.msg === "string" ? e.msg : "is invalid";
    return field ? `${field}: ${message}` : message;
  });
  return `Some details weren't accepted. ${parts.join("; ")}.`;
}
