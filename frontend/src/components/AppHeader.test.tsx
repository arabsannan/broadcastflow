import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderWithClient } from "../test/utils";
import { AppHeader } from "./AppHeader";

describe("AppHeader on small screens", () => {
  it("opens and closes the menu, announcing its state", async () => {
    renderWithClient(<AppHeader />);
    const menu = screen.getByRole("button", { name: "Menu" });
    const nav = screen.getByRole("navigation", { name: "Main", hidden: true });

    expect(menu).toHaveAttribute("aria-expanded", "false");
    expect(menu).toHaveAttribute("aria-controls", nav.id);
    expect(nav).toHaveClass("hidden");

    await userEvent.click(menu);
    expect(menu).toHaveAttribute("aria-expanded", "true");
    expect(nav).not.toHaveClass("hidden");

    await userEvent.click(menu);
    expect(nav).toHaveClass("hidden");
  });

  it("closes the menu after choosing a page", async () => {
    renderWithClient(<AppHeader />);
    const menu = screen.getByRole("button", { name: "Menu" });
    await userEvent.click(menu);

    await userEvent.click(screen.getByRole("link", { name: "History" }));

    expect(menu).toHaveAttribute("aria-expanded", "false");
  });
});
