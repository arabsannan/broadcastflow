import type { AppConfig, CampaignStatus, WhatsAppStatus } from "../types";

export function campaign(overrides: Partial<CampaignStatus> = {}): CampaignStatus {
  return {
    id: "c1",
    name: "Launch",
    status: "completed",
    total: 3,
    sent: 3,
    failed: 0,
    unconfirmed: 0,
    current_contact: null,
    created_at: "2026-11-30T10:00:00Z",
    last_error: null,
    ...overrides,
  };
}

export function whatsapp(state: WhatsAppStatus["state"], message = "msg"): WhatsAppStatus {
  return { state, connected: state === "connected", message };
}

export function appConfig(overrides: Partial<AppConfig> = {}): AppConfig {
  return {
    mode: "local",
    sender: "dry_run",
    message_delay_seconds: 3,
    max_template_length: 4096,
    max_campaign_name_length: 100,
    max_message_length: 4096,
    max_upload_bytes: 2097152,
    max_contacts: 5000,
    ...overrides,
  };
}
