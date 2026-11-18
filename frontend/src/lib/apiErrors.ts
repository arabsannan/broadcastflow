import { isAxiosError } from "axios";

const FALLBACK_MESSAGE = "Something went wrong. Please try again.";

/**
 * Turns an API call failure into a message a user can act on.
 *
 * The backend returns errors as `{ detail, code }`, where `detail` is a
 * human-readable sentence (see backend/app/core/errors.py).
 */
export function getErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    if (!error.response) {
      return "Can't reach the BroadcastFlow server. Check that the backend is running.";
    }
    const detail = (error.response.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
  }
  return FALLBACK_MESSAGE;
}
