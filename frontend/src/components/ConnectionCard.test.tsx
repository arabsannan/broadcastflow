import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders, type AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import { whatsapp } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { ConnectionCard } from "./ConnectionCard";

vi.mock("../services/api");

function config(sender: "selenium" | "dry_run") {
  vi.mocked(api.getConfig).mockResolvedValue({
    sender,
    message_delay_seconds: 3,
    max_template_length: 4096,
    max_campaign_name_length: 100,
    max_message_length: 4096,
    max_upload_bytes: 2097152,
    max_contacts: 5000,
    mode: "local",
  });
}

beforeEach(() => config("selenium"));

describe("ConnectionCard", () => {
  it.each([
    ["disconnected", "Not connected", "Connect", /open WhatsApp Web/],
    ["starting", "Opening…", "Connecting…", /browser window is opening/],
    ["awaiting_qr", "Waiting for login", "Connecting…", /scan the QR code/],
    ["connected", "Connected", "Disconnect", /^Ready to send\.$/],
  ] as const)("in state %s shows its pill, action and guidance once", async (state, label, action, guidance) => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp(state, "server says hi"));
    renderWithClient(<ConnectionCard />);

    expect(await screen.findByText(label)).toBeInTheDocument();
    expect(screen.getAllByText(label)).toHaveLength(1); // the pill only, no repeated text
    expect(screen.queryByText("server says hi")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: action })).toBeInTheDocument();
    expect(screen.getByText(guidance)).toBeInTheDocument();
  });

  it("explains an error with the server's message", async () => {
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(
      whatsapp("error", "Could not open Chrome. Check that it is installed.")
    );
    renderWithClient(<ConnectionCard />);

    expect(await screen.findByText("Couldn't connect")).toBeInTheDocument();
    expect(screen.getByText("Could not open Chrome. Check that it is installed.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("says no real messages are sent when connected in dry-run mode", async () => {
    config("dry_run");
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(
      whatsapp("connected", "Connected (dry run: no real messages are sent)")
    );
    renderWithClient(<ConnectionCard />);

    expect(await screen.findByText("Ready to send. Dry run: no real messages are sent.")).toBeInTheDocument();
    expect(screen.queryByText("Connected (dry run: no real messages are sent)")).not.toBeInTheDocument();
  });

  it("doesn't promise a browser window in dry-run mode", async () => {
    config("dry_run");
    vi.mocked(api.getWhatsAppStatus).mockResolvedValue(whatsapp("disconnected"));
    renderWithClient(<ConnectionCard />);

    expect(
      await screen.findByText(
        "Connect to start a simulated WhatsApp session. No browser opens and nothing is sent."
      )
    ).toBeInTheDocument();
    expect(screen.queryByText(/its own browser window/)).not.toBeInTheDocument();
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
