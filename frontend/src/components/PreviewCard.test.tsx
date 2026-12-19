import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { PreviewQuery } from "../hooks/usePreview";
import type { PreviewResponse } from "../types";
import { PreviewCard } from "./PreviewCard";

function response(names: string[], overrides: Partial<PreviewResponse> = {}): PreviewResponse {
  return {
    items: names.map((name, i) => ({
      name,
      phone: `+23324123456${i}`,
      rendered_message: `Hi ${name}, see you Sunday`,
    })),
    unknown_placeholders: [],
    missing_values: {},
    too_long: 0,
    max_message_length: 4096,
    ...overrides,
  };
}

/** Just the parts of the query result PreviewCard reads. */
function query(data: PreviewResponse | undefined, extra: Partial<PreviewQuery> = {}): PreviewQuery {
  return {
    data,
    isError: false,
    error: null,
    isFetching: false,
    isStale: false,
    ...extra,
  } as PreviewQuery;
}

const FIVE = ["Ama", "Kofi", "Esi", "Yaw", "Abena"];

function renderCard(data: PreviewResponse | undefined, importId = "i1", extra = {}) {
  const view = render(
    <PreviewCard preview={query(data, extra)} template="Hi {{name}}" importId={importId} />
  );
  return {
    ...view,
    update: (next: PreviewResponse | undefined, nextImportId = importId) =>
      view.rerender(
        <PreviewCard preview={query(next)} template="Hi {{name}}" importId={nextImportId} />
      ),
  };
}

const previous = () => screen.getByRole("button", { name: "Previous sample" });
const next = () => screen.getByRole("button", { name: "Next sample" });
// The message is split into spans to highlight the filled-in name, so match
// the whole paragraph rather than one text node.
const isMessage = (_: string, el: Element | null) =>
  el?.tagName === "P" && /, see you Sunday$/.test(el.textContent ?? "");
const shownMessage = () => screen.getByText(isMessage);

describe("PreviewCard", () => {
  it("shows one message at a time, starting with the first", () => {
    renderCard(response(FIVE));

    expect(screen.getAllByText(isMessage)).toHaveLength(1);
    expect(shownMessage()).toHaveTextContent("Hi Ama, see you Sunday");
    expect(screen.getByText("1 of 5")).toBeInTheDocument();
  });

  it("steps forward and back", async () => {
    renderCard(response(FIVE));

    await userEvent.click(next());
    await userEvent.click(next());
    expect(shownMessage()).toHaveTextContent("Hi Esi");
    expect(screen.getByText("3 of 5")).toBeInTheDocument();

    await userEvent.click(previous());
    expect(shownMessage()).toHaveTextContent("Hi Kofi");
    expect(screen.getByText("2 of 5")).toBeInTheDocument();
  });

  it("works with the keyboard", async () => {
    renderCard(response(FIVE));
    const user = userEvent.setup();

    next().focus();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");

    expect(screen.getByText("3 of 5")).toBeInTheDocument();
  });

  it("disables Previous on the first sample and Next on the last", async () => {
    renderCard(response(FIVE));
    expect(previous()).toBeDisabled();
    expect(next()).toBeEnabled();

    for (let i = 0; i < 4; i++) await userEvent.click(next());

    expect(screen.getByText("5 of 5")).toBeInTheDocument();
    expect(next()).toBeDisabled();
    expect(previous()).toBeEnabled();
  });

  it("announces the counter to screen readers", () => {
    renderCard(response(FIVE));

    expect(screen.getByText("1 of 5")).toHaveAttribute("aria-live", "polite");
  });

  it("hides the controls when there is only one sample", () => {
    renderCard(response(["Ama"]));

    expect(shownMessage()).toHaveTextContent("Hi Ama");
    expect(screen.queryByRole("button", { name: /sample/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/of 1/)).not.toBeInTheDocument();
  });

  it("shows the last sample when a new response has fewer than the current position", async () => {
    const { update } = renderCard(response(FIVE));
    for (let i = 0; i < 4; i++) await userEvent.click(next()); // on 5 of 5

    update(response(["Ama", "Kofi"]));

    expect(shownMessage()).toHaveTextContent("Hi Kofi");
    expect(screen.getByText("2 of 2")).toBeInTheDocument();
    expect(next()).toBeDisabled();
    await userEvent.click(previous());
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
  });

  it("keeps the position when the template changes for the same upload", async () => {
    const { update } = renderCard(response(FIVE));
    await userEvent.click(next());

    update(response(FIVE));

    expect(screen.getByText("2 of 5")).toBeInTheDocument();
  });

  it("goes back to the first sample when the upload changes", async () => {
    const { update } = renderCard(response(FIVE), "upload-1");
    await userEvent.click(next());
    await userEvent.click(next());

    update(response(["Yaa", "Kwame", "Efua"]), "upload-2");

    expect(shownMessage()).toHaveTextContent("Hi Yaa");
    expect(screen.getByText("1 of 3")).toBeInTheDocument();
  });

  it("keeps the warnings and an undimmed stale result while the next loads", () => {
    renderCard(
      response(FIVE, { too_long: 2, missing_values: { company: 3 } }),
      "i1",
      { isStale: true }
    );

    expect(screen.getByRole("alert")).toHaveTextContent("2 message(s) would be longer than");
    expect(screen.getByText(/contacts have no value for/)).toBeInTheDocument();
    const busy = shownMessage().closest("[aria-busy]");
    expect(busy).toHaveAttribute("aria-busy", "true");
    expect(busy).not.toHaveClass("opacity-60");
  });

  it("keeps the loading and error states", () => {
    const { rerender } = render(
      <PreviewCard preview={query(undefined)} template="Hi {{name}}" importId="i1" />
    );
    expect(screen.getByText("Rendering preview…")).toBeInTheDocument();

    rerender(
      <PreviewCard
        preview={query(undefined, { isError: true, error: new Error("boom") })}
        template="Hi {{name}}"
        importId="i1"
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't preview the message.");
  });

  it("shows nothing to page through when there are no samples", () => {
    renderCard(response([]));

    expect(screen.queryByText(/see you Sunday/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /sample/ })).not.toBeInTheDocument();
  });
});
