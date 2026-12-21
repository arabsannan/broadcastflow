// GENERATED FILE - do not edit by hand.
// Source: the backend's Pydantic schemas (backend/app/models/schemas.py).
// Regenerate from backend/: python scripts/generate_ts_types.py

export interface AppConfig {
  mode: "local" | "demo";
  sender: "selenium" | "dry_run";
  message_delay_seconds: number;
  max_template_length: number;
  max_campaign_name_length: number;
  max_message_length: number;
  max_upload_bytes: number;
  max_contacts: number;
}

export interface Body_upload_contacts_api_upload_post {
  file: string;
  default_region?: string | null;
}

export interface CampaignCreateRequest {
  import_id: string;
  template: string;
  name?: string | null;
}

export interface CampaignStatus {
  id: string;
  name: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled" | "interrupted";
  total: number;
  sent: number;
  failed: number;
  unconfirmed: number;
  current_contact: string | null;
  created_at: string;
  last_error: string | null;
}

export interface Contact {
  name: string;
  phone: string;
  valid: boolean;
  error: string | null;
  fields: Record<string, string>;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface PreviewItem {
  name: string;
  phone: string;
  rendered_message: string;
}

export interface PreviewRequest {
  import_id: string;
  template: string;
}

export interface PreviewResponse {
  items: PreviewItem[];
  unknown_placeholders: string[];
  missing_values: Record<string, number>;
  too_long: number;
  max_message_length: number;
}

export interface Recipient {
  name: string;
  phone: string;
  status: "pending" | "sending" | "sent" | "sent_unconfirmed" | "failed" | "unknown";
  error: string | null;
}

export interface RecipientPage {
  items: Recipient[];
  total: number;
  limit: number;
  offset: number;
}

export interface UploadResponse {
  import_id: string;
  fields: string[];
  total: number;
  valid_count: number;
  invalid_count: number;
  contacts: Contact[];
}

export interface ValidationError {
  loc: (string | number)[];
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

export interface WhatsAppStatus {
  state: "disconnected" | "starting" | "awaiting_qr" | "connected" | "error";
  connected: boolean;
  message: string;
}
