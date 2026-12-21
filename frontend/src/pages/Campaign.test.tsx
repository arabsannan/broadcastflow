import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import type { PreviewResponse, UploadResponse } from "../types";
import { campaign, whatsapp } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { Campaign } from "./Campaign";

vi.mock("../services/api");

const UPLOAD: UploadResponse = {
  import_id: "i1",
  fields: ["name", "phone"],
  total: 2,
  valid_count: 2,
  invalid_count: 0,
  contacts: [],
};

function preview(overrides: Partial<PreviewResponse> = {}): PreviewResponse {
  return {
    items: [{ name: "Ama", phone: "+233241234567", rendered_message: "Hi Ama, " }],
    unknown_placeholders: [],
    missing_values: {},
    too_long: 0,
    max_message_length: 4096,
    ...overrides,
  };
}

beforeEach(() => {
  vi.mocked(api.uploadContacts).mockResolvedValue(UPLOAD);
  vi.mocked(api.previewTemplate).mockResolvedValue(preview());
  vi.mocked(api.getConfig).mockResolvedValue({
    sender: "dry_run",
    message_delay_seconds: 3,
    max_template_length: 4096,
    max_campaign_name_length: 100,
    max_message_length: 4096,
    max_upload_bytes: 2097152,
    max_contacts: 5000,
    mode: "local",
  });
  vi.mocked(api.getCampaign).mockResolvedValue(campaign({ status: "running" }));
});

async function uploadFile() {
  renderWithClient(
    <Routes>
      <Route path="/" element={<Campaign />} />
      <Route path="/campaigns/:id" element={<p>Campaign detail page</p>} />
    </Routes>
  );
  const input = screen.getByLabelText("Choose a contacts file (.csv or .xlsx)");
  await userEvent.upload(input, new File(["Name,Number"], "c.csv", { type: "text/csv" }));
}

const sendButton = () => screen.getByRole("button", { name: "Review and send" });
const templateBox = () => screen.getByPlaceholderText("Hi {{name}}, ...");
const nameBox = () => screen.getByLabelText("Campaign name (optional)");

async function confirmAndSend() {
  await waitFor(() => expect(sendButton()).toBeEnabled());
  await userEvent.click(sendButton());
  await userEvent.click(screen.getByLabelText(/consent to message them/));
  await userEvent.click(screen.getByRole("button", { name: "Send to 2 people" }));
}

describe("Campaign page send flow", () => {
  it("blocks sending while WhatsApp is disconnected and says why", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("disconnected"));
    await uploadFile();

    expect(await screen.findByText("Connect WhatsApp above before sending.")).toBeInTheDocument();
    expect(sendButton()).toBeDisabled();
  });

  it("blocks sending when the template uses fields the contacts don't have", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    vi.mocked(api.previewTemplate).mockResolvedValue(preview({ unknown_placeholders: ["shoe"] }));
    await uploadFile();

    expect(await screen.findByText(/Remove \{\{shoe\}\}/)).toBeInTheDocument();
    expect(sendButton()).toBeDisabled();
  });

  it("never starts a campaign without confirmation", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    await uploadFile();
    await waitFor(() => expect(sendButton()).toBeEnabled());

    await userEvent.click(sendButton());

    expect(await screen.findByRole("dialog", { name: "Send to 2 people?" })).toBeInTheDocument();
    expect(api.createCampaign).not.toHaveBeenCalled();
  });

  it("starts after confirmation and goes to the campaign's page", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    vi.mocked(api.createCampaign).mockResolvedValue(campaign({ id: "new", status: "pending" }));
    await uploadFile();
    await waitFor(() => expect(sendButton()).toBeEnabled());
    await userEvent.click(sendButton());

    await userEvent.click(screen.getByLabelText(/consent to message them/));
    await userEvent.click(screen.getByRole("button", { name: "Send to 2 people" }));

    await waitFor(() =>
      expect(api.createCampaign).toHaveBeenCalledWith("i1", "Hi {{name}}, ", undefined)
    );
    expect(await screen.findByText("Campaign detail page")).toBeInTheDocument();
    expect(api.createCampaign).toHaveBeenCalledTimes(1);
  });

  it("keeps the send bar steady while the template is edited", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    await uploadFile();
    await waitFor(() => expect(sendButton()).toBeEnabled());

    await userEvent.type(templateBox(), "welcome");

    expect(screen.queryByText("Checking the template…")).not.toBeInTheDocument();
    expect(screen.getByText(/Ready to send to/)).toBeInTheDocument();
    expect(sendButton()).toBeEnabled();
  });

  it("closes the dialog if the latest check finds a problem", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    await uploadFile();
    await waitFor(() => expect(sendButton()).toBeEnabled());
    vi.mocked(api.previewTemplate).mockResolvedValue(preview({ unknown_placeholders: ["shoe"] }));

    await userEvent.type(templateBox(), "{{{{shoe}}");
    await userEvent.click(sendButton());

    expect(await screen.findByText(/Remove \{\{shoe\}\}/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sendButton()).toBeDisabled();
    expect(api.createCampaign).not.toHaveBeenCalled();
  });

  it("returns focus to Send when the dialog is cancelled", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    await uploadFile();
    await waitFor(() => expect(sendButton()).toBeEnabled());
    await userEvent.click(sendButton());

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sendButton()).toHaveFocus();
  });
});

describe("Campaign page name", () => {
  beforeEach(() => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    vi.mocked(api.createCampaign).mockResolvedValue(campaign({ id: "new", status: "pending" }));
  });

  it("sends the typed name, trimmed", async () => {
    await uploadFile();
    await userEvent.type(nameBox(), "  Choir practice  ");

    await confirmAndSend();

    await waitFor(() =>
      expect(api.createCampaign).toHaveBeenCalledWith("i1", "Hi {{name}}, ", "Choir practice")
    );
  });

  it("leaves a blank name to the automatic one", async () => {
    await uploadFile();
    await userEvent.type(nameBox(), "   ");

    await confirmAndSend();

    await waitFor(() =>
      expect(api.createCampaign).toHaveBeenCalledWith("i1", "Hi {{name}}, ", undefined)
    );
  });

  it("limits the name to the server's maximum length", async () => {
    await uploadFile();

    await waitFor(() => expect(nameBox()).toHaveAttribute("maxlength", "100"));
  });
});
