import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ConfirmSendDialog } from "./ConfirmSendDialog";

function renderDialog(overrides: Partial<Parameters<typeof ConfirmSendDialog>[0]> = {}) {
  const props = {
    open: true,
    recipients: 120,
    sampleMessage: "Hi Ama, see you Sunday",
    delaySeconds: 3,
    sending: false,
    onConfirm: vi.fn(),
    onCancel: vi.fn(),
    ...overrides,
  };
  render(<ConfirmSendDialog {...props} />);
  return props;
}

describe("ConfirmSendDialog", () => {
  it("shows the count, a sample message and the estimated time", () => {
    renderDialog();

    expect(screen.getByRole("dialog", { name: "Send to 120 people?" })).toBeInTheDocument();
    expect(screen.getByText("Hi Ama, see you Sunday")).toBeInTheDocument();
    expect(screen.getByText("about 6 minutes")).toBeInTheDocument();
  });

  it("waits for the latest message check before it can send", async () => {
    renderDialog({ checking: true });
    await userEvent.click(screen.getByLabelText(/consent to message them/));

    expect(screen.getByText("Checking the latest message…")).toBeInTheDocument();
    expect(screen.queryByText("Hi Ama, see you Sunday")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send to 120 people" })).toBeDisabled();
  });

  it("needs the consent box ticked before sending", async () => {
    const props = renderDialog();
    const send = screen.getByRole("button", { name: "Send to 120 people" });

    expect(send).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/consent to message them/));
    await userEvent.click(send);

    expect(props.onConfirm).toHaveBeenCalledTimes(1);
  });

  it("cancels", async () => {
    const props = renderDialog();

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(props.onCancel).toHaveBeenCalled();
    expect(props.onConfirm).not.toHaveBeenCalled();
  });

  it("disables both buttons while the campaign is starting", () => {
    renderDialog({ sending: true });

    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Starting…" })).toBeDisabled();
  });

  it("uses the singular for one recipient", () => {
    renderDialog({ recipients: 1 });

    expect(screen.getByRole("dialog", { name: "Send to 1 person?" })).toBeInTheDocument();
  });
});
