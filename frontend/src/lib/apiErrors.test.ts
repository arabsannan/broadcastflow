import { AxiosError, AxiosHeaders, type AxiosResponse } from "axios";
import { describe, expect, it } from "vitest";
import { getErrorMessage, NETWORK_MESSAGE } from "./apiErrors";

function apiError(status: number, data: unknown): AxiosError {
  const response = {
    status,
    data,
    statusText: "",
    headers: {},
    config: { headers: new AxiosHeaders() },
  } as AxiosResponse;
  return new AxiosError("Request failed", "ERR_BAD_REQUEST", undefined, undefined, response);
}

describe("getErrorMessage", () => {
  it("shows the backend's detail sentence", () => {
    const error = apiError(400, {
      detail: "Missing required column(s): number",
      code: "missing_columns",
    });
    expect(getErrorMessage(error)).toBe("Missing required column(s): number");
  });

  it("explains validation errors field by field", () => {
    const error = apiError(422, {
      code: "validation_error",
      detail: [
        { loc: ["body", "template"], msg: "String should have at most 4096 characters" },
        { loc: ["query", "limit"], msg: "Input should be greater than or equal to 1" },
      ],
    });
    expect(getErrorMessage(error)).toBe(
      "Some details weren't accepted. template: String should have at most 4096 characters; " +
        "limit: Input should be greater than or equal to 1."
    );
  });

  it("says the server can't be reached when there is no response", () => {
    const error = new AxiosError("Network Error", "ERR_NETWORK");
    expect(getErrorMessage(error)).toBe(NETWORK_MESSAGE);
  });

  it.each([
    ["an empty detail", apiError(500, { detail: "  " })],
    ["no body", apiError(500, undefined)],
    ["a non-axios error", new Error("boom")],
    ["a thrown string", "boom"],
  ])("falls back to a generic message for %s", (_, error) => {
    expect(getErrorMessage(error)).toBe("Something went wrong. Please try again.");
  });
});
