import axios from "axios";
import type {
  AppConfig,
  CampaignStatus,
  PreviewResponse,
  RecipientPage,
  RecipientStatus,
  UploadResponse,
  WhatsAppStatus,
} from "../types";

// The backend refuses state-changing requests without this header (CSRF
// mitigation, see backend/app/core/security.py). Other websites can't add it.
const client = axios.create({
  baseURL: "/api",
  headers: { "X-BroadcastFlow-Client": "web" },
});

export async function uploadContacts(
  file: File,
  defaultRegion?: string
): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (defaultRegion) formData.append("default_region", defaultRegion);
  const { data } = await client.post<UploadResponse>("/upload", formData);
  return data;
}

export async function previewTemplate(
  importId: string,
  template: string
): Promise<PreviewResponse> {
  const { data } = await client.post<PreviewResponse>("/preview", {
    import_id: importId,
    template,
  });
  return data;
}

export async function connectWhatsApp(): Promise<WhatsAppStatus> {
  const { data } = await client.post<WhatsAppStatus>("/whatsapp/connect");
  return data;
}

export async function getWhatsAppStatus(): Promise<WhatsAppStatus> {
  const { data } = await client.get<WhatsAppStatus>("/whatsapp/status");
  return data;
}

export async function createCampaign(
  importId: string,
  template: string,
  name?: string
): Promise<CampaignStatus> {
  const { data } = await client.post<CampaignStatus>("/campaigns", {
    import_id: importId,
    template,
    name,
  });
  return data;
}

export async function listCampaigns(): Promise<CampaignStatus[]> {
  const { data } = await client.get<CampaignStatus[]>("/campaigns");
  return data;
}

export async function getCampaign(id: string): Promise<CampaignStatus> {
  const { data } = await client.get<CampaignStatus>(`/campaigns/${id}`);
  return data;
}

export async function getCampaignRecipients(
  id: string,
  params: { status?: RecipientStatus; limit?: number; offset?: number } = {}
): Promise<RecipientPage> {
  const { data } = await client.get<RecipientPage>(`/campaigns/${id}/recipients`, {
    params,
  });
  return data;
}

export async function cancelCampaign(id: string): Promise<CampaignStatus> {
  const { data } = await client.post<CampaignStatus>(`/campaigns/${id}/cancel`);
  return data;
}

export async function resumeCampaign(id: string): Promise<CampaignStatus> {
  const { data } = await client.post<CampaignStatus>(`/campaigns/${id}/resume`);
  return data;
}

export async function retryFailedRecipients(id: string): Promise<CampaignStatus> {
  const { data } = await client.post<CampaignStatus>(`/campaigns/${id}/retry`);
  return data;
}

/** A plain link target: the browser downloads the CSV itself (GET, no header needed). */
export function campaignExportUrl(id: string): string {
  return `/api/campaigns/${encodeURIComponent(id)}/export.csv`;
}

export async function disconnectWhatsApp(): Promise<WhatsAppStatus> {
  const { data } = await client.post<WhatsAppStatus>("/whatsapp/disconnect");
  return data;
}

export async function checkHealth(): Promise<{ status: string }> {
  const { data } = await client.get<{ status: string }>("/health");
  return data;
}

export async function getConfig(): Promise<AppConfig> {
  const { data } = await client.get<AppConfig>("/config");
  return data;
}
