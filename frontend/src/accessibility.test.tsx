import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { ProgressCard } from "./components/ProgressCard";
import * as api from "./services/api";
import { campaign, whatsapp } from "./test/fixtures";
import { renderWithClient } from "./test/utils";

vi.mock("./services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./services/api")>();
  return {
    ...Object.fromEntries(Object.keys(actual).map((key) => [key, vi.fn()])),
    campaignExportUrl: actual.campaignExportUrl,
  };
});

beforeEach(() => {
  vi.mocked(api.checkHealth).mockResolvedValue({ status: "ok" });
  vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
  vi.mocked(api.listCampaigns).mockResolvedValue([campaign()]);
  vi.mocked(api.getCampaign).mockResolvedValue(campaign({ name: "Launch" }));
  vi.mocked(api.getCampaignRecipients).mockResolvedValue({
    items: [],
    total: 0,
    limit: 50,
    offset: 0,
  });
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

describe("accessibility", () => {
  it.each([
    ["/", /^Good (morning|afternoon|evening)\.$/],
    ["/campaign", "New campaign"],
    ["/history", "History"],
    ["/campaigns/c1", "Launch"],
  ])("page %s has exactly one h1", async (route, title) => {
    renderWithClient(<App />, { route });

    expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("describes campaign progress to assistive technology", async () => {
    vi.mocked(api.getCampaign).mockResolvedValue(
      campaign({ status: "running", total: 4, sent: 2, failed: 1 })
    );
    renderWithClient(<ProgressCard campaignId="c1" />);

    const bar = await screen.findByRole("progressbar", { name: "Messages attempted" });
    expect(bar).toHaveAttribute("aria-valuenow", "75");
    expect(bar).toHaveAttribute("aria-valuetext", "3 of 4 attempted");
  });

  it("gives the campaign table a caption", async () => {
    renderWithClient(<App />, { route: "/history" });

    expect(await screen.findByRole("table", { name: "Campaigns, newest first" })).toBeInTheDocument();
    expect(screen.getAllByRole("columnheader")[0]).toHaveAttribute("scope", "col");
  });
});
