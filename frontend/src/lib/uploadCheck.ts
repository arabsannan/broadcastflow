const ACCEPTED_EXTENSIONS = [".csv", ".xlsx"];
export const ACCEPT_ATTRIBUTE = ACCEPTED_EXTENSIONS.join(",");

/** Catch obvious problems before uploading. The server checks again; this
 *  only saves a round trip and gives a quicker, clearer message. */
export function checkContactsFile(file: File, maxBytes: number | null): string | null {
  const name = file.name.toLowerCase();
  if (name.endsWith(".xls")) {
    return "Old Excel .xls files aren't supported. In Excel, choose File > Save As > Excel Workbook (.xlsx).";
  }
  if (!ACCEPTED_EXTENSIONS.some((ext) => name.endsWith(ext))) {
    return "Please choose a .csv or .xlsx file.";
  }
  if (maxBytes !== null && file.size > maxBytes) {
    return `The file is too large. The maximum size is ${formatMegabytes(maxBytes)}.`;
  }
  return null;
}

function formatMegabytes(bytes: number): string {
  const mb = bytes / (1024 * 1024);
  return `${Number.isInteger(mb) ? mb : mb.toFixed(1)} MB`;
}

/** The row a contact came from as the user sees it in their spreadsheet:
 *  row 1 is the header, so the first contact is row 2. */
export function spreadsheetRow(contactIndex: number): number {
  return contactIndex + 2;
}
