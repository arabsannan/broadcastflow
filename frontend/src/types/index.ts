// These mirror app/models/schemas.py in the backend, field for field.
// If you change one side, change the other.

export interface Contact {
  name: string;
  phone: string;
  valid: boolean;
  error: string | null;
  /** Values of the file's other columns, keyed by field name. */
  fields: Record<string, string>;
}

export interface UploadResponse {
  import_id: string;
  /** Every merge field the template can use, in column order. */
  fields: string[];
  total: number;
  valid_count: number;
  invalid_count: number;
  contacts: Contact[];
}

export interface PreviewItem {
  name: string;
  phone: string;
  rendered_message: string;
}

export interface PreviewResponse {
  items: PreviewItem[];
  unknown_placeholders: string[];
  /** Used fields that some valid contacts leave empty: field -> how many. */
  missing_values: Record<string, number>;
  /** Valid contacts whose filled-in message is over `max_message_length`. */
  too_long: number;
  max_message_length: number;
}

export type CampaignRunStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "cancelled"
  | "interrupted";

export interface CampaignStatus {
  id: string;
  name: string;
  status: CampaignRunStatus;
  total: number;
  /** Every message that went out, confirmed or not. */
  sent: number;
  failed: number;
  /** Of `sent`: messages WhatsApp didn't visibly confirm. */
  unconfirmed: number;
  current_contact: string | null;
  created_at: string;
  last_error: string | null;
}

export type WhatsAppState =
  | "disconnected"
  | "starting"
  | "awaiting_qr"
  | "connected"
  | "error";

export interface WhatsAppStatus {
  state: WhatsAppState;
  connected: boolean;
  message: string;
}

export type RecipientStatus =
  | "pending"
  | "sending"
  | "sent"
  | "sent_unconfirmed"
  | "failed"
  | "unknown";

export interface Recipient {
  name: string;
  phone: string;
  status: RecipientStatus;
  error: string | null;
}

export interface RecipientPage {
  items: Recipient[];
  total: number;
  limit: number;
  offset: number;
}
