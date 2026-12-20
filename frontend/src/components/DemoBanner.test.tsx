import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { appConfig } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { DemoBanner } from "./DemoBanner";

vi.mock("../services/api");

describe("DemoBanner", () => {
  it("tells demo visitors that nothing is sent and data is shared", async () => {
    vi.mocked(api.getConfig).mockResolvedValue(appConfig({ mode: "demo" }));
    renderWithClient(<DemoBanner />);

    expect(await screen.findByText("Demo mode: no messages are sent.")).toBeInTheDocument();
    expect(screen.getByText(/don't upload real contacts/)).toBeInTheDocument();
  });

  it("is not shown in the local app", async () => {
    vi.mocked(api.getConfig).mockResolvedValue(appConfig({ mode: "local" }));
    const { container } = renderWithClient(<DemoBanner />);

    await waitFor(() => expect(api.getConfig).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
