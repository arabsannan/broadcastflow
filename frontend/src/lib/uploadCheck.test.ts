import { describe, expect, it } from "vitest";
import { checkContactsFile, spreadsheetRow } from "./uploadCheck";

function file(name: string, bytes = 10): File {
  return new File(["x".repeat(bytes)], name);
}

describe("checkContactsFile", () => {
  it.each(["contacts.csv", "CONTACTS.XLSX", "my list.xlsx"])("accepts %s", (name) => {
    expect(checkContactsFile(file(name), 1000)).toBeNull();
  });

  it("explains how to convert old .xls files", () => {
    expect(checkContactsFile(file("old.xls"), 1000)).toMatch(/Save As > Excel Workbook/);
  });

  it.each(["notes.txt", "contacts.csv.exe", "contacts"])("rejects %s", (name) => {
    expect(checkContactsFile(file(name), 1000)).toBe("Please choose a .csv or .xlsx file.");
  });

  it("rejects files over the server's limit", () => {
    expect(checkContactsFile(file("big.csv", 2048), 2 * 1024 * 1024)).toBeNull();
    expect(checkContactsFile(file("big.csv", 2048), 1024)).toBe(
      "The file is too large. The maximum size is 0.0 MB."
    );
  });

  it("skips the size check until the limit is known", () => {
    expect(checkContactsFile(file("big.csv", 5000), null)).toBeNull();
  });
});

describe("spreadsheetRow", () => {
  it("counts the header row", () => {
    expect(spreadsheetRow(0)).toBe(2);
    expect(spreadsheetRow(41)).toBe(43);
  });
});
