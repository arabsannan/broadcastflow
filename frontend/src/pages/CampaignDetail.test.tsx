import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders, type AxiosResponse } from "axios";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import type { CampaignStatus, RecipientPage } from "../types";
import { campaign } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { CampaignDetail } from "./CampaignDetail";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/api")>();
  return {
    ...Object.fromEntries(Object.keys(actual).map((key) => [key, vi.fn()])),
    campaignExportUrl: actual.campaignExportUrl,
  };
});

const RECIPIENTS: RecipientPage = {
  items: [
    { name: "Ama", phone: "+233241234567", status: "sent", error: null },
    { name: "Kofi", phone: "+233201234567", status: "failed", error: "Not on WhatsApp" },
  ],
  total: 2,
  limit: 50,
  offset: 0,
};

function showCampaign(data: CampaignStatus) {
  vi.mocked(api.getCampaign).mockResolvedValue(data);
  renderWithClient(
    <Routes>
      <Route path="/campaigns/:id" element={<CampaignDetail />} />
    </Routes>,
    { route: `/campaigns/${data.id}` }
  );
}

beforeEach(() => {
  vi.mocked(api.getCampaignRecipients).mockResolvedValue(RECIPIENTS);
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
});

async function confirmDialog() {
  await userEvent.click(await screen.findByLabelText(/consent to message them/));
  const dialog = screen.getByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: /^Send to/ }));
}

describe("CampaignDetail", () => {
  it("loads the campaign from the URL, so a refresh keeps showing progress", async () => {
    showCampaign(campaign({ id: "c9", name: "Sunday reminder", status: "running", sent: 1 }));

    expect(await screen.findByRole("heading", { level: 1, name: "Sunday reminder" })).toBeInTheDocument();
    expect(api.getCampaign).toHaveBeenCalledWith("c9");
    expect(screen.getByText("Send progress")).toBeInTheDocument();
  });

  it("shows each recipient's outcome, with the reason for failures", async () => {
    showCampaign(campaign({ status: "completed", sent: 1, failed: 1, total: 2 }));

    const row = (await screen.findByText("Kofi")).closest("tr");
    expect(row).not.toBeNull();
    expect(within(row as HTMLElement).getByText("Failed")).toBeInTheDocument();
    expect(within(row as HTMLElement).getByText("Not on WhatsApp")).toBeInTheDocument();
  });

  it("filters recipients by status", async () => {
    showCampaign(campaign({ status: "completed", failed: 1 }));
    await screen.findByText("Kofi");

    await userEvent.selectOptions(screen.getByLabelText("Show"), "failed");

    await waitFor(() =>
      expect(api.getCampaignRecipients).toHaveBeenLastCalledWith("c1", {
        status: "failed",
        limit: 50,
        offset: 0,
      })
    );
  });

  it("cancels a running campaign", async () => {
    showCampaign(campaign({ status: "running" }));
    vi.mocked(api.cancelCampaign).mockResolvedValue(campaign({ status: "running" }));

    await userEvent.click(await screen.findByRole("button", { name: "Cancel sending" }));

    expect(api.cancelCampaign).toHaveBeenCalledWith("c1");
  });

  it("resumes an interrupted campaign only after confirmation", async () => {
    showCampaign(campaign({ status: "interrupted", total: 5, sent: 2, failed: 0 }));
    vi.mocked(api.resumeCampaign).mockResolvedValue(campaign({ status: "pending" }));

    await userEvent.click(await screen.findByRole("button", { name: "Resume (3 not yet sent)" }));
    expect(api.resumeCampaign).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog", { name: "Send to 3 people?" })).toBeInTheDocument();
    await confirmDialog();

    await waitFor(() => expect(api.resumeCampaign).toHaveBeenCalledWith("c1"));
  });

  it("retries failed recipients as a new campaign and opens it", async () => {
    vi.mocked(api.getCampaign).mockImplementation((id) =>
      Promise.resolve(
        id === "new"
          ? campaign({ id: "new", name: "Retry: Launch", status: "pending" })
          : campaign({ status: "completed", sent: 2, failed: 1 })
      )
    );
    vi.mocked(api.retryFailedRecipients).mockResolvedValue(
      campaign({ id: "new", name: "Retry: Launch", status: "pending" })
    );
    renderWithClient(
      <Routes>
        <Route path="/campaigns/:id" element={<CampaignDetail />} />
      </Routes>,
      { route: "/campaigns/c1" }
    );

    await userEvent.click(await screen.findByRole("button", { name: "Retry 1 failed" }));
    expect(screen.getByRole("dialog", { name: "Send to 1 person?" })).toBeInTheDocument();
    await confirmDialog();

    expect(await screen.findByRole("heading", { level: 1, name: "Retry: Launch" })).toBeInTheDocument();
    expect(api.retryFailedRecipients).toHaveBeenCalledWith("c1");
  });

  it("offers the results as a CSV download", async () => {
    showCampaign(campaign({ id: "c7" }));

    const link = await screen.findByRole("link", { name: "Export CSV" });
    expect(link).toHaveAttribute("href", "/api/campaigns/c7/export.csv");
  });

  it("hides actions that don't apply", async () => {
    showCampaign(campaign({ status: "completed", sent: 3, failed: 0 }));
    await screen.findByRole("link", { name: "Export CSV" });

    expect(screen.queryByRole("button", { name: /Cancel sending|Resume|Retry/ })).toBeNull();
  });

  it("shows an error for an unknown campaign", async () => {
    const response = {
      status: 404,
      data: { detail: "Campaign not found.", code: "campaign_not_found" },
      statusText: "",
      headers: {},
      config: { headers: new AxiosHeaders() },
    } as AxiosResponse;
    vi.mocked(api.getCampaign).mockRejectedValue(
      new AxiosError("404", "ERR_BAD_REQUEST", undefined, undefined, response)
    );
    renderWithClient(
      <Routes>
        <Route path="/campaigns/:id" element={<CampaignDetail />} />
      </Routes>,
      { route: "/campaigns/nope" }
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Campaign not found.");
  });
});
