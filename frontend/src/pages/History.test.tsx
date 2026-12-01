import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError } from "axios";
import { describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { campaign } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { History } from "./History";

vi.mock("../services/api");

describe("History", () => {
  it("shows a loading state first", () => {
    vi.mocked(api.listCampaigns).mockReturnValue(new Promise(() => {}));
    renderWithClient(<History />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading campaigns…");
    expect(screen.queryByText(/No campaigns yet/)).not.toBeInTheDocument();
  });

  it("shows an error with retry instead of a misleading empty list", async () => {
    vi.mocked(api.listCampaigns)
      .mockRejectedValueOnce(new AxiosError("Network Error", "ERR_NETWORK"))
      .mockResolvedValue([campaign({ name: "Back again" })]);
    renderWithClient(<History />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Couldn't load campaigns. Can't reach the BroadcastFlow server");
    expect(screen.queryByText(/No campaigns yet/)).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Back again")).toBeInTheDocument();
  });

  it("shows the empty state when there are no campaigns", async () => {
    vi.mocked(api.listCampaigns).mockResolvedValue([]);
    renderWithClient(<History />);

    expect(await screen.findByText(/No campaigns yet/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows the campaigns", async () => {
    vi.mocked(api.listCampaigns).mockResolvedValue([
      campaign({ id: "a", name: "Launch" }),
      campaign({ id: "b", name: "Reminder", status: "failed" }),
    ]);
    renderWithClient(<History />);

    await waitFor(() => expect(screen.getAllByRole("row")).toHaveLength(3));
    expect(screen.getByText("Reminder")).toBeInTheDocument();
  });
});
