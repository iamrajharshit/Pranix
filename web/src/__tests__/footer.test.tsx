// SPDX-License-Identifier: AGPL-3.0-only
// The footer asks for feedback on Instagram; the AGPL source offer lives only in the Terms of use,
// where every visitor can still reach the code (owner, 17 Dec 2026).
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SiteFooter } from "../components/Shell";
import { HowWeCalculate, Legal } from "../screens/InfoPages";

describe("footer and the source offer", () => {
  it("the footer points to Instagram for feedback and no longer to the repository", () => {
    const { container } = render(<SiteFooter />);
    const ig = screen.getByRole("link", { name: /Instagram, @Pranix\.ai/ });
    expect(ig.getAttribute("href")).toBe("https://www.instagram.com/pranix.ai/");
    expect(ig.getAttribute("rel")).toContain("noopener");
    expect(container.textContent).toContain("Feedback and suggestions:");
    expect(container.innerHTML).not.toContain("github.com");
  });

  it("the Terms of use still offer the source code under the AGPL", () => {
    render(<Legal />);
    fireEvent.click(screen.getByRole("tab", { name: "Terms of use" }));
    expect(screen.getByText(/Open source under AGPL-3\.0\./)).toBeTruthy();
    expect(screen.getByRole("link", { name: "source code" }).getAttribute("href")).toBe("https://github.com/iamrajharshit/Pranix");
  });

  it("How we calculate keeps the credits but no longer mentions the source", () => {
    const { container } = render(<HowWeCalculate />);
    expect(screen.getByRole("heading", { name: "Credits" })).toBeTruthy();
    expect(container.innerHTML).not.toMatch(/github\.com|open source/i);
  });
});
