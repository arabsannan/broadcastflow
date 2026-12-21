import { createEvent, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import type { Contact, UploadResponse } from "../types";
import { appConfig } from "../test/fixtures";
import { renderWithClient } from "../test/utils";
import { UploadCard } from "./UploadCard";

vi.mock("../services/api");

const CSV = new File(["Name,Number\nAma,+233241234567\n"], "contacts.csv", { type: "text/csv" });

function contact(name: string, valid: boolean, error: string | null = null): Contact {
  return { name, phone: "+233241234567", valid, error, fields: {} };
}

function response(contacts: Contact[]): UploadResponse {
  const valid = contacts.filter((c) => c.valid).length;
  return {
    import_id: "i1",
    fields: ["name", "phone"],
    total: contacts.length,
    valid_count: valid,
    invalid_count: contacts.length - valid,
    contacts,
  };
}

beforeEach(() => {
  vi.mocked(api.getConfig).mockResolvedValue({
    sender: "dry_run",
    message_delay_seconds: 3,
    max_template_length: 4096,
    max_campaign_name_length: 100,
    max_message_length: 4096,
    max_upload_bytes: 1024,
    max_contacts: 5000,
    mode: "local",
  });
  vi.mocked(api.uploadContacts).mockResolvedValue(response([contact("Ama", true)]));
});

const fileInput = () => screen.getByLabelText("Choose a contacts file (.csv or .xlsx)") as HTMLInputElement;

describe("UploadCard", () => {
  it("can be reached and used with the keyboard", async () => {
    const onUploaded = vi.fn();
    renderWithClient(<UploadCard onUploaded={onUploaded} />);
    const user = userEvent.setup();

    await user.tab(); // the country selector
    await user.tab(); // the file input

    expect(fileInput()).toHaveFocus();
    expect(fileInput()).not.toHaveClass("hidden");
    await user.upload(fileInput(), CSV);
    await waitFor(() => expect(onUploaded).toHaveBeenCalled());
  });

  it("offers sample contacts in the demo and uploads them like a file", async () => {
    vi.mocked(api.getConfig).mockResolvedValue(appConfig({ mode: "demo" }));
    const onUploaded = vi.fn();
    renderWithClient(<UploadCard onUploaded={onUploaded} />);

    await userEvent.click(await screen.findByRole("button", { name: "Try with sample contacts" }));

    await waitFor(() => expect(onUploaded).toHaveBeenCalled());
    const [file, region] = vi.mocked(api.uploadContacts).mock.calls[0];
    expect(file.name).toBe("sample-contacts.csv");
    expect(await file.text()).toMatch(/^Name,Number,/);
    expect(region).toBeUndefined();
  });

  it("doesn't offer sample contacts in the local app", async () => {
    renderWithClient(<UploadCard onUploaded={vi.fn()} />);

    await waitFor(() => expect(api.getConfig).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Try with sample contacts" })).toBeNull();
  });

  it("accepts a dropped file", async () => {
    renderWithClient(<UploadCard onUploaded={vi.fn()} />);
    const zone = fileInput().closest("label") as HTMLElement;

    const drop = createEvent.drop(zone);
    Object.defineProperty(drop, "dataTransfer", { value: { files: [CSV] } });
    fireEvent(zone, drop);

    await waitFor(() => expect(api.uploadContacts).toHaveBeenCalledWith(CSV, undefined));
    expect(await screen.findByText("contacts.csv")).toBeInTheDocument();
  });

  it("uploads the same file again after choosing it twice", async () => {
    renderWithClient(<UploadCard onUploaded={vi.fn()} />);

    await userEvent.upload(fileInput(), CSV);
    await waitFor(() => expect(api.uploadContacts).toHaveBeenCalledTimes(1));
    expect(fileInput().value).toBe("");
    await userEvent.upload(fileInput(), CSV);

    await waitFor(() => expect(api.uploadContacts).toHaveBeenCalledTimes(2));
  });

  it("rejects the wrong file type without uploading", async () => {
    renderWithClient(<UploadCard onUploaded={vi.fn()} />);

    await userEvent.upload(fileInput(), new File(["x"], "notes.txt"), { applyAccept: false });

    expect(await screen.findByRole("alert")).toHaveTextContent("Please choose a .csv or .xlsx file.");
    expect(api.uploadContacts).not.toHaveBeenCalled();
  });

  it("rejects a file over the size limit without uploading", async () => {
    renderWithClient(<UploadCard onUploaded={vi.fn()} />);
    await waitFor(() => expect(api.getConfig).toHaveBeenCalled());
    await screen.findByText(/Drop a \.csv/);

    await userEvent.upload(fileInput(), new File(["x".repeat(4096)], "big.csv"));

    expect(await screen.findByRole("alert")).toHaveTextContent("The file is too large.");
    expect(api.uploadContacts).not.toHaveBeenCalled();
  });

  it("lists every invalid row with its spreadsheet row number", async () => {
    const contacts = [
      contact("Ama", true),
      ...Array.from({ length: 7 }, (_, i) => contact(`Bad ${i}`, false, "Invalid phone number")),
    ];
    vi.mocked(api.uploadContacts).mockResolvedValue(response(contacts));
    renderWithClient(<UploadCard onUploaded={vi.fn()} />);

    await userEvent.upload(fileInput(), CSV);
    await userEvent.click(await screen.findByText("Show the 7 rows that won't be sent"));

    const rows = screen.getAllByText(/^Row \d+$/);
    expect(rows).toHaveLength(7);
    expect(rows[0]).toHaveTextContent("Row 3"); // header is row 1, Ama is row 2
    expect(screen.getByText("Bad 6")).toBeInTheDocument();
  });
});
