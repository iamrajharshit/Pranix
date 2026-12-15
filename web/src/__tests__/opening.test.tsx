// SPDX-License-Identifier: AGPL-3.0-only
// The "Opening your map" screen (owner, 15 Dec 2026): a light astrolabe, no images, still the same message.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Opening from "../components/Opening";
import { PLANET_COLOR } from "../dashboard/config";

describe("Opening", () => {
  it("says what is happening and draws the nine planets, with no images", () => {
    const { container } = render(<Opening />);
    expect(screen.getByRole("status").textContent).toContain("Opening your map");
    const fills = [...container.querySelectorAll("circle")].map((c) => c.getAttribute("fill"));
    for (const p of ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]) expect(fills).toContain(PLANET_COLOR[p]);
    expect(container.querySelectorAll("img, image")).toHaveLength(0);
    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true"); // decoration: the text says it
  });
});
