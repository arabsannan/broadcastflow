import { screen, waitFor } from "@testing-library/react";
import { AxiosError } from "axios";
import { describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { renderWithClient } from "../test/utils";
import { ServerStatusBanner } from "./ServerStatusBanner";

vi.mock("../services/api");

describe("ServerStatusBanner", () => {
  it("warns when the backend can't be reached", async () => {
    vi.mocked(api.checkHealth).mockRejectedValue(new AxiosError("Network Error", "ERR_NETWORK"));
    renderWithClient(<ServerStatusBanner />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the BroadcastFlow server"
    );
  });

  it("stays hidden while the backend is healthy", async () => {
    vi.mocked(api.checkHealth).mockResolvedValue({ status: "ok" });
    renderWithClient(<ServerStatusBanner />);

    await waitFor(() => expect(api.checkHealth).toHaveBeenCalled());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
