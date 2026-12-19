// API types are generated from the backend's schemas into api.gen.ts
// (run `python scripts/generate_ts_types.py` in backend/; CI checks it is
// current). This file only re-exports them and names the parts the UI uses.
import type { CampaignStatus, Recipient, WhatsAppStatus } from "./api.gen";

export type {
  AppConfig,
  CampaignStatus,
  Contact,
  PreviewItem,
  PreviewResponse,
  Recipient,
  RecipientPage,
  UploadResponse,
  WhatsAppStatus,
} from "./api.gen";

export type CampaignRunStatus = CampaignStatus["status"];
export type RecipientStatus = Recipient["status"];
export type WhatsAppState = WhatsAppStatus["state"];
