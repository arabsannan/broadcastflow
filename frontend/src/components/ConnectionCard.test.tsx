import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { whatsapp } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { ConnectionCard } from "./ConnectionCard";

vi.mock("../services/api");

describe("ConnectionCard", () => {
  it.each([
    ["disconnected", "Not connected", "Connect", /open WhatsApp Web/],
    ["starting", "Opening…", "Connecting…", /browser window is opening/],
    ["awaiting_qr", "Waiting for login", "Connecting…", /scan the QR code/],
    ["error", "Couldn't connect", "Try again", /try again/],
    ["connected", "Connected", "Disconnect", /Ready to send/],
  ] as const)("in state %s shows its label, action and guidance", async (state, label, action, guidance) => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp(state, "server says hi"));
    renderWithClient(<ConnectionCard />);

    expect(await screen.findByText(label)).toBeInTheDocument();
    expect(screen.getByText("server says hi")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: action })).toBeInTheDocument();
    expect(screen.getByText(guidance)).toBeInTheDocument();
  });

  it("disables the button while connecting so it can't be pressed twice", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("awaiting_qr"));
    renderWithClient(<ConnectionCard />);

    expect(await screen.findByRole("button", { name: "Connecting…" })).toBeDisabled();
  });

  it("connects and shows the new state straight away", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("disconnected"));
    vi.mocked(api.connectWhatsApp).mockResolvedValue(whatsapp("starting"));
    renderWithClient(<ConnectionCard />);

    await userEvent.click(await screen.findByRole("button", { name: "Connect" }));

    expect(await screen.findByText("Opening…")).toBeInTheDocument();
  });

  it("disconnects", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    vi.mocked(api.disconnectWhatsApp).mockResolvedValue(whatsapp("disconnected"));
    renderWithClient(<ConnectionCard />);

    await userEvent.click(await screen.findByRole("button", { name: "Disconnect" }));

    expect(await screen.findByText("Not connected")).toBeInTheDocument();
  });

  it("explains why disconnecting was refused", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("connected"));
    const response = {
      status: 409,
      data: { detail: "A campaign is still sending.", code: "campaign_in_progress" },
      statusText: "",
      headers: {},
      config: { headers: new AxiosHeaders() },
    } as AxiosResponse;
    vi.mocked(api.disconnectWhatsApp).mockRejectedValue(
      new AxiosError("409", "ERR_BAD_REQUEST", undefined, undefined, response)
    );
    renderWithClient(<ConnectionCard />);

    await userEvent.click(await screen.findByRole("button", { name: "Disconnect" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("A campaign is still sending.");
  });

  it("shows a loading state before the first status arrives", () => {
    vi.mocked(api.getWhatsAppStatus).mockReturnValue(new Promise(() => {}));
    renderWithClient(<ConnectionCard />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading the WhatsApp connection…");
  });
});
