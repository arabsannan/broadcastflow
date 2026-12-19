/** Why the campaign can't be sent yet, or null when it can. */
export function sendBlocker(state: {
  hasUpload: boolean;
  validCount: number;
  template: string;
  unknownPlaceholders: string[];
  tooLong: number;
  connected: boolean;
  alreadyStarted: boolean;
}): string | null {
  if (state.alreadyStarted) return "This campaign has started. Upload a file to start another.";
  if (!state.hasUpload) return "Upload your contacts first.";
  if (state.validCount === 0) return "None of the uploaded contacts are valid.";
  if (!state.template.trim()) return "Write a message template first.";
  if (state.unknownPlaceholders.length > 0) {
    const fields = state.unknownPlaceholders.map((f) => `{{${f}}}`).join(", ");
    return `Remove ${fields}: your contacts don't have that field.`;
  }
  if (state.tooLong > 0) return "Some messages are too long. Shorten the template.";
  if (!state.connected) return "Connect WhatsApp above before sending.";
  return null;
}

/** "about 3 minutes" for an estimated sending time. */
export function describeDuration(seconds: number): string {
  if (seconds < 60) return "under a minute";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `about ${minutes} minute${minutes === 1 ? "" : "s"}`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return `about ${hours} hour${hours === 1 ? "" : "s"}${rest ? ` ${rest} min` : ""}`;
}
